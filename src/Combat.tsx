import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import {
  AdditiveBlending, Color, DynamicDrawUsage, InstancedMesh, MathUtils,
  Object3D, PointLight, Quaternion, Vector3, type Camera,
} from 'three'
import type { RadarContact } from './CockpitRadar'
import type { FlightInputRef } from './flight'
import {
  clearSpacerWeapons, createSpacerWeapons, disposeSpacerWeapons, fireSpacerWeapon,
  updateSpacerWeapons, weaponIds, weaponSpecs, type SpacerWeapon,
} from './SpacerWeapons'
import {
  createFleet, disposeFleet, fleetUrls, hitContact, hullCapacity, initialWaveSize, traceFleet, updateFleet,
  type VegaAttack, type VegaContact, type VegaFleet, type VegaStage, type VegaVariant,
} from './VegaFleet'
import { clearVegaWeapons, createVegaWeapons, disposeVegaWeapons, updateVegaWeapons } from './VegaWeapons'

const sparkCapacity = 144
const scanRange = 128
export const lockDuration = 5
const rearmAlignment = Math.cos(MathUtils.degToRad(4))
const up = new Vector3(0, 1, 0)
const muzzleColors = { disintegrator: '#62bfff', blade: '#ff795d', missile: '#ffb36b' } satisfies Record<SpacerWeapon, string>

export interface FlightTelemetry {
  range: number
  locked: boolean
  lockRemaining: number
  lockTargetId: number | null
  weapon: SpacerWeapon
  shotWeapon: SpacerWeapon | null
  shots: number
  hits: number
  destroyed: number
  contact: boolean
  integrity: number
  cooldown: number
  hitFlash: number
  bearing: number
  pitch: number
  targetX: number
  targetY: number
  targetVisible: boolean
  stage: VegaStage
  wave: number
  waveSize: number
  launched: number
  remaining: number
  targetKind: VegaVariant | null
  hitDestroyed: boolean
  shield: number
  shieldHit: number
  incoming: VegaAttack | null
  incomingX: number
  incomingY: number
  incomingZ: number
  mission: 'active' | 'defeat'
  radarContacts: readonly RadarContact[]
}

export const initialTelemetry: FlightTelemetry = {
  range: 0,
  locked: false,
  lockRemaining: 0,
  lockTargetId: null,
  weapon: 'disintegrator',
  shotWeapon: null,
  shots: 0,
  hits: 0,
  destroyed: 0,
  contact: false,
  integrity: 0,
  cooldown: 0,
  hitFlash: 0,
  bearing: 0,
  pitch: 0,
  targetX: 0,
  targetY: 0,
  targetVisible: false,
  stage: 'approach',
  wave: 1,
  waveSize: initialWaveSize,
  launched: 0,
  remaining: initialWaveSize,
  targetKind: null,
  hitDestroyed: false,
  shield: 1,
  shieldHit: 0,
  incoming: null,
  incomingX: 0,
  incomingY: 0,
  incomingZ: 0,
  mission: 'active',
  radarContacts: [],
}

interface CombatProps {
  input: FlightInputRef
  onTelemetry: (telemetry: FlightTelemetry) => void
  onShot?: (kind: SpacerWeapon) => void
  onImpact?: (destroyed: boolean) => void
  onShieldHit?: (kind: VegaAttack) => void
}

function createSimulation() {
  let seed = 1419

  return {
    telemetryClock: 0,
    lastLocked: false,
    lastWeapon: 'disintegrator' as SpacerWeapon,
    lastStage: 'approach' as VegaStage,
    lastLaunched: 0,
    lastThreat: null as VegaAttack | null,
    shots: 0,
    hits: 0,
    destroyed: 0,
    cooldowns: { disintegrator: 0, blade: 0, missile: 0 } satisfies Record<SpacerWeapon, number>,
    shotWeapon: null as SpacerWeapon | null,
    lockTarget: null as VegaContact | null,
    releasedTarget: null as VegaContact | null,
    lockRemaining: 0,
    lastFlash: 0,
    hitDestroyed: false,
    pulseFlash: 0,
    impactFlash: 0,
    sparkCursor: 0,
    shield: 1,
    shieldHit: 0,
    quietTime: 0,
    random: () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
      return seed / 4294967296
    },
    sparks: Array.from({ length: sparkCapacity }, () => ({
      position: new Vector3(),
      velocity: new Vector3(),
      orientation: new Quaternion(),
      color: new Color(),
      remaining: 0,
      lifespan: 0,
      size: 0,
    })),
    transform: new Object3D(),
    cameraDirection: new Vector3(),
    cameraPosition: new Vector3(),
    cameraRotation: new Quaternion(),
    shipInverse: new Quaternion(),
    directionToThreat: new Vector3(),
    muzzle: new Vector3(),
    aim: new Vector3(),
    end: new Vector3(),
    projected: new Vector3(),
    hit: { contact: null as VegaContact | null, fraction: 0 },
    fadedColor: new Color(),
  }
}

type Simulation = ReturnType<typeof createSimulation>

function updateLock(sim: Simulation, fleet: VegaFleet, elapsed: number, engaged: boolean) {
  if (!engaged) {
    sim.lockTarget = sim.releasedTarget = null
    sim.lockRemaining = 0
    return
  }

  if (sim.lockTarget) {
    sim.lockRemaining = Math.max(0, sim.lockRemaining - elapsed)
    if (sim.lockRemaining > 0 && sim.lockTarget.object.visible) return

    sim.releasedTarget = sim.lockTarget.object.visible ? sim.lockTarget : null
    sim.lockTarget = null
    sim.lockRemaining = 0
    return
  }

  if (sim.releasedTarget) {
    // Let the pilot steer away before the same acquisition can start again.
    const alignment = sim.aim.copy(sim.releasedTarget.object.position).sub(sim.cameraPosition)
      .normalize().dot(sim.cameraDirection)
    if (sim.releasedTarget.object.visible && alignment > rearmAlignment) return
    sim.releasedTarget = null
  }

  sim.end.copy(sim.cameraPosition).addScaledVector(sim.cameraDirection, scanRange)
  traceFleet(sim.cameraPosition, sim.end, fleet, sim.hit)
  if (sim.hit.contact) {
    sim.lockTarget = sim.hit.contact
    sim.lockRemaining = lockDuration
  }
}

function radarSnapshot(fleet: VegaFleet, sim: Simulation, selected: VegaContact | null, locked: boolean) {
  const contacts: RadarContact[] = []
  for (const contact of fleet.contacts) {
    if (!contact.object.visible) continue

    const { x, y, z } = sim.aim.copy(contact.object.position).sub(sim.cameraPosition).applyQuaternion(sim.shipInverse)
    contacts.push({ id: contact.index + 1, kind: contact.variant, x, y, z,
      selected: selected === contact, locked: locked && selected === contact })
  }
  return contacts
}

function closestInView(fleet: VegaFleet, camera: Camera, projected: Vector3) {
  let best: VegaContact | null = null
  let bestRank = Infinity
  for (const contact of fleet.contacts) {
    if (!contact.object.visible) continue

    projected.copy(contact.object.position).project(camera)
    if (Math.abs(projected.x) > 1 || Math.abs(projected.y) > 1
      || projected.z < -1 || projected.z > 1) continue
    const rank = projected.x ** 2 + projected.y ** 2
    if (rank < bestRank) {
      best = contact
      bestRank = rank
    }
  }
  return best
}

function pursuitTarget(fleet: VegaFleet, sim: Simulation) {
  let chosen: VegaContact | null = null
  let bestRank = Infinity
  for (const contact of fleet.contacts) {
    if (!contact.object.visible) continue

    const offset = sim.aim.copy(contact.object.position).sub(sim.cameraPosition)
    const distance = offset.length()
    const alignment = offset.dot(sim.cameraDirection) / Math.max(distance, 0.001)
    const rank = 1 - alignment + distance * 0.004
    if (rank < bestRank) {
      bestRank = rank
      chosen = contact
    }
  }
  return chosen
}

function emitSparks(sim: Simulation, position: Vector3, large: boolean) {
  const count = large ? 96 : 22
  for (let index = 0; index < count; index += 1) {
    const spark = sim.sparks[sim.sparkCursor]
    sim.sparkCursor = (sim.sparkCursor + 1) % sparkCapacity
    const vertical = sim.random() * 2 - 1
    const angle = sim.random() * Math.PI * 2
    const horizontal = Math.sqrt(1 - vertical * vertical)
    const velocity = 1.2 + sim.random() * (large ? 11 : 4.5)
    spark.velocity.set(
      Math.cos(angle) * horizontal, vertical, Math.sin(angle) * horizontal,
    )
    spark.orientation.setFromUnitVectors(up, spark.velocity)
    spark.velocity.multiplyScalar(velocity)
    spark.position.copy(position).addScaledVector(spark.velocity, large ? 0.044 : 0.011)
    spark.remaining = spark.lifespan = (large ? 0.55 : 0.18) + sim.random() * (large ? 0.8 : 0.32)
    spark.size = 0.015 + sim.random() * (large ? 0.073 : 0.029)

    const heat = sim.random()
    spark.color.setRGB(3.2 + heat * 1.4, 0.37 + heat * 1.95, 0.06 + heat * 0.5)
  }
}

function updateSparkMesh(sim: Simulation, sparks: InstancedMesh, dt: number) {
  const transform = sim.transform
  let index = 0
  for (const spark of sim.sparks) {
    if (spark.remaining <= 0) continue
    spark.remaining -= dt
    if (spark.remaining <= 0) continue

    spark.position.addScaledVector(spark.velocity, dt)
    spark.velocity.multiplyScalar(Math.exp(-dt * 1.2))
    const heat = spark.remaining / spark.lifespan
    const size = spark.size * (0.25 + 0.75 * heat)
    transform.position.copy(spark.position)
    transform.quaternion.copy(spark.orientation)
    transform.scale.set(size, size * 3.8, size)
    transform.updateMatrix()
    sparks.setMatrixAt(index, transform.matrix)
    sparks.setColorAt(index, sim.fadedColor.copy(spark.color).multiplyScalar(heat))
    index += 1
  }

  sparks.count = index
  sparks.instanceMatrix.needsUpdate = true
  if (sparks.instanceColor) sparks.instanceColor.needsUpdate = true
}

export function Combat({ input, onTelemetry, onShot, onImpact, onShieldHit }: CombatProps) {
  const [classic, serpent, carrier] = useGLTF(fleetUrls)
  const fleet = useMemo(() => createFleet(classic.scene, serpent.scene, carrier.scene),
    [classic.scene, serpent.scene, carrier.scene])
  const simulated = useMemo(createSimulation, [])
  const weapons = useMemo(createVegaWeapons, [])
  const arsenal = useMemo(createSpacerWeapons, [])
  const sparks = useRef<InstancedMesh>(null)
  const fireLight = useRef<PointLight>(null)
  const impactLight = useRef<PointLight>(null)

  useLayoutEffect(() => {
    const sparkMesh = sparks.current
    if (sparkMesh) {
      sparkMesh.count = 0
      sparkMesh.instanceMatrix.setUsage(DynamicDrawUsage)
      // Allocate the color attribute before the first frame uses it.
      sparkMesh.setColorAt(sparkCapacity - 1, simulated.fadedColor)
      sparkMesh.instanceColor?.setUsage(DynamicDrawUsage)
    }
  }, [simulated])

  useLayoutEffect(() => () => disposeFleet(fleet), [fleet])
  useLayoutEffect(() => () => disposeVegaWeapons(weapons), [weapons])
  useLayoutEffect(() => () => disposeSpacerWeapons(arsenal), [arsenal])

  useFrame(({ camera }, delta) => {
    const sparkMesh = sparks.current
    const muzzleLight = fireLight.current
    const hitLight = impactLight.current
    if (!sparkMesh || !muzzleLight || !hitLight) return

    const sim = simulated
    const controls = input.current
    if (!controls.active || sim.shield <= 0) return
    const dt = Math.min(delta, 0.05)
    const weapon = controls.weapon
    for (const kind of weaponIds) {
      sim.cooldowns[kind] = Math.max(0, sim.cooldowns[kind] - dt)
    }
    sim.lastFlash = Math.max(0, sim.lastFlash - dt * 3.3)
    sim.pulseFlash *= Math.exp(-dt * 28)
    sim.impactFlash *= Math.exp(-dt * 8)
    sim.shieldHit = Math.max(0, sim.shieldHit - dt * 2.4)
    sim.quietTime += dt

    camera.getWorldDirection(sim.cameraDirection)
    camera.getWorldPosition(sim.cameraPosition)
    camera.getWorldQuaternion(sim.cameraRotation)
    updateFleet(fleet, delta, dt, sim.cameraPosition)
    updateVegaWeapons(weapons, fleet, dt, sim.cameraPosition, sim.cameraDirection, controls.velocity)

    let telemetryDirty = false
    if (weapons.frameDamage > 0) {
      sim.shield = Math.max(0, sim.shield - weapons.frameDamage)
      sim.shieldHit = 1
      sim.quietTime = 0
      telemetryDirty = true
      if (weapons.damageKind) onShieldHit?.(weapons.damageKind)
    } else if (sim.quietTime > 4.25) {
      sim.shield = Math.min(1, sim.shield + 0.052 * dt)
    }

    const defeated = sim.shield <= 0
    if (defeated) {
      clearVegaWeapons(weapons, sim.cameraPosition)
      clearSpacerWeapons(arsenal)
    }
    const engaged = fleet.stage === 'combat' && !defeated
    updateLock(sim, fleet, delta, engaged)
    const fireHeld = controls.keys.has('Space') || controls.firePointers.size > 0
    if (!engaged) {
      controls.fireQueued = false
    } else if (sim.cooldowns[weapon] === 0 && (controls.fireQueued || fireHeld)) {
      const { cooldown, speed } = weaponSpecs[weapon]
      const lock = sim.lockTarget
      const muzzleX = sim.shots % 2 === 0 ? -0.74 : 0.74
      sim.muzzle.set(muzzleX, -0.46, -2.35).applyQuaternion(sim.cameraRotation).add(sim.cameraPosition)
      if (lock) {
        const distance = sim.muzzle.distanceTo(lock.object.position)
        const closingSpeed = speed - lock.velocity.dot(sim.cameraDirection)
        const leadTime = distance / Math.max(speed * 0.65, closingSpeed)
        sim.aim.copy(lock.object.position).addScaledVector(lock.velocity, leadTime * 0.9)
      } else {
        const seen = closestInView(fleet, camera, sim.projected)
        const depth = seen ? sim.aim.copy(seen.object.position).sub(sim.cameraPosition).dot(sim.cameraDirection) : 36
        sim.aim.copy(sim.cameraPosition).addScaledVector(sim.cameraDirection, depth)
      }
      if (fireSpacerWeapon(arsenal, weapon, sim.muzzle, sim.aim.sub(sim.muzzle).normalize(), lock)) {
        sim.shots += 1
        controls.shotSequence += 1
        sim.cooldowns[weapon] = cooldown
        sim.shotWeapon = weapon
        sim.pulseFlash = 1
        muzzleLight.position.copy(sim.muzzle)
        muzzleLight.color.set(muzzleColors[weapon])
        telemetryDirty = true
        onShot?.(weapon)
      }
      controls.fireQueued = false
    }

    updateSpacerWeapons(arsenal, fleet, dt, (contact, position, kind) => {
      sim.hits += 1
      sim.lastFlash = 1
      const destroyed = hitContact(fleet, contact, weaponSpecs[kind].damage)
      sim.hitDestroyed = destroyed
      sim.impactFlash = destroyed ? 5 : 2
      hitLight.position.copy(position)
      emitSparks(sim, position, destroyed)
      if (destroyed) {
        sim.destroyed += 1
        if (sim.lockTarget === contact) {
          sim.lockTarget = null
          sim.lockRemaining = 0
        }
      }
      telemetryDirty = true
      onImpact?.(destroyed)
    })

    const lockedContact = sim.lockTarget
    controls.trackingTarget = lockedContact?.object.position ?? null
    muzzleLight.intensity = sim.pulseFlash * 14
    hitLight.intensity = sim.impactFlash * 18
    updateSparkMesh(sim, sparkMesh, dt)

    const locked = lockedContact !== null
    sim.telemetryClock += dt
    if (sim.telemetryClock > 0.1 || telemetryDirty || locked !== sim.lastLocked || weapon !== sim.lastWeapon
      || fleet.stage !== sim.lastStage || fleet.launched !== sim.lastLaunched || weapons.incoming !== sim.lastThreat) {
      sim.telemetryClock = 0
      sim.lastLocked = locked
      sim.lastWeapon = weapon
      sim.lastStage = fleet.stage
      sim.lastLaunched = fleet.launched
      sim.lastThreat = weapons.incoming
      const target = fleet.stage === 'combat' && !defeated
        ? lockedContact ?? closestInView(fleet, camera, sim.projected) ?? pursuitTarget(fleet, sim)
        : null
      if (target) sim.projected.copy(target.object.position).project(camera)
      sim.shipInverse.copy(sim.cameraRotation).invert()
      if (weapons.incoming) {
        sim.directionToThreat.copy(weapons.threat).sub(sim.cameraPosition).applyQuaternion(sim.shipInverse).normalize()
      } else {
        sim.directionToThreat.set(0, 0, 0)
      }
      onTelemetry({
        range: target ? Math.round(sim.cameraPosition.distanceTo(target.object.position)) : 0,
        locked,
        lockRemaining: sim.lockRemaining,
        lockTargetId: lockedContact ? lockedContact.index + 1 : null,
        weapon,
        shotWeapon: sim.shotWeapon,
        shots: sim.shots,
        hits: sim.hits,
        destroyed: sim.destroyed,
        contact: target !== null,
        integrity: target ? target.hull / hullCapacity : 0,
        cooldown: sim.cooldowns[weapon] / weaponSpecs[weapon].cooldown,
        hitFlash: sim.lastFlash,
        bearing: MathUtils.radToDeg(Math.atan2(sim.cameraDirection.x, -sim.cameraDirection.z)),
        pitch: MathUtils.radToDeg(Math.asin(MathUtils.clamp(sim.cameraDirection.y, -1, 1))),
        targetX: sim.projected.x,
        targetY: sim.projected.y,
        targetVisible: target !== null && Math.abs(sim.projected.x) < 1 && Math.abs(sim.projected.y) < 1
          && sim.projected.z >= -1 && sim.projected.z <= 1,
        stage: fleet.stage,
        wave: fleet.wave,
        waveSize: fleet.waveSize,
        launched: fleet.launched,
        remaining: fleet.remaining,
        targetKind: target?.variant ?? null,
        hitDestroyed: sim.hitDestroyed,
        shield: sim.shield,
        shieldHit: sim.shieldHit,
        incoming: weapons.incoming,
        incomingX: sim.directionToThreat.x,
        incomingY: sim.directionToThreat.y,
        incomingZ: sim.directionToThreat.z,
        mission: defeated ? 'defeat' : 'active',
        radarContacts: radarSnapshot(fleet, sim, target, locked),
      })
    }
  })

  return (
    <>
      <primitive object={fleet.group} />
      <primitive object={weapons.group} />
      <primitive object={arsenal.group} />
      <instancedMesh ref={sparks} args={[undefined, undefined, sparkCapacity]} frustumCulled={false}>
        <octahedronGeometry args={[1, 0]} />
        <meshBasicMaterial transparent opacity={0.92} depthWrite={false}
          blending={AdditiveBlending} toneMapped={false} />
      </instancedMesh>
      <pointLight ref={fireLight} color="#62bfff" intensity={0} distance={5} />
      <pointLight ref={impactLight} color="#ff9a42" intensity={0} distance={26} />
    </>
  )
}
