import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef, type RefObject } from 'react'
import { MathUtils, PointLight, Quaternion, Vector3, type Camera } from 'three'
import type { RadarContact } from './CockpitRadar'
import { createExplosionEffects, disposeExplosionEffects, emitExplosion, updateExplosions } from './ExplosionEffects'
import type { FlightInputRef } from './flight'
import { createSightSweep, findSightTarget, rememberSightFrame } from './SightSweep'
import {
  clearSpacerWeapons, createSpacerWeapons, disposeSpacerWeapons, fireSpacerWeapon,
  updateSpacerWeapons, weaponIds, weaponSpecs, type SpacerWeapon,
} from './SpacerWeapons'
import {
  createFleet, disposeFleet, fleetUrls, hitContact, hullCapacity, initialWaveSize, updateFleet,
  type VegaAttack, type VegaContact, type VegaFleet, type VegaStage, type VegaVariant,
} from './VegaFleet'
import { clearVegaWeapons, createVegaWeapons, disposeVegaWeapons, updateVegaWeapons } from './VegaWeapons'

export const lockDuration = 5
const shieldFeedbackSeconds = 0.62
const rearmAlignment = Math.cos(MathUtils.degToRad(4))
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
  damageKind: VegaAttack | null
  damageSequence: number
  damageX: number
  damageY: number
  damageZ: number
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
  damageKind: null,
  damageSequence: 0,
  damageX: 0,
  damageY: 0,
  damageZ: 0,
  incoming: null,
  incomingX: 0,
  incomingY: 0,
  incomingZ: 0,
  mission: 'active',
  radarContacts: [],
}

interface CombatProps {
  input: FlightInputRef
  trackingHud: RefObject<HTMLDivElement | null>
  onTelemetry: (telemetry: FlightTelemetry) => void
  onShot?: (kind: SpacerWeapon) => void
  onImpact?: (destroyed: boolean) => void
  onShieldHit?: (kind: VegaAttack) => void
}

function createSimulation(fleet: VegaFleet) {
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
    damageSequence: 0,
    lockTarget: null as VegaContact | null,
    releasedTarget: null as VegaContact | null,
    lockRemaining: 0,
    sight: createSightSweep(fleet),
    lastFlash: 0,
    hitDestroyed: false,
    pulseFlash: 0,
    impactFlash: 0,
    shield: 1,
    quietTime: 0,
    cameraDirection: new Vector3(),
    cameraPosition: new Vector3(),
    cameraRotation: new Quaternion(),
    shipInverse: new Quaternion(),
    directionToThreat: new Vector3(),
    muzzle: new Vector3(),
    aim: new Vector3(),
    projected: new Vector3(),
  }
}

type Simulation = ReturnType<typeof createSimulation>

function updateLock(sim: Simulation, fleet: VegaFleet, elapsed: number, engaged: boolean) {
  const { sight, cameraPosition, cameraRotation } = sim
  if (!engaged) {
    sim.lockTarget = sim.releasedTarget = null
    sim.lockRemaining = 0
    sight.ready = false
    return
  }

  if (sim.lockTarget) {
    sim.lockRemaining = Math.max(0, sim.lockRemaining - elapsed)
    if (sim.lockRemaining > 0 && sim.lockTarget.object.visible) return

    sim.releasedTarget = sim.lockTarget.object.visible ? sim.lockTarget : null
    sim.lockTarget = null
    sim.lockRemaining = 0
    // The next sweep begins at the handoff, outside the previous automatic tracking interval.
    rememberSightFrame(sight, fleet, cameraPosition, cameraRotation)
    return
  }

  const ignored = sim.releasedTarget
  if (ignored) {
    // Let the pilot steer away before the same acquisition can start again.
    const alignment = sim.aim.copy(ignored.object.position).sub(cameraPosition)
      .normalize().dot(sim.cameraDirection)
    if (!ignored.object.visible || alignment <= rearmAlignment) sim.releasedTarget = null
  }

  sim.lockTarget = findSightTarget(sight, fleet, cameraPosition, cameraRotation, elapsed, ignored)
  if (sim.lockTarget) {
    sim.lockRemaining = lockDuration
    sight.ready = false
  } else {
    rememberSightFrame(sight, fleet, cameraPosition, cameraRotation)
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

function positionTrackingHud(element: HTMLDivElement, projected: Vector3) {
  if (!Number.isFinite(projected.x) || !Number.isFinite(projected.y)) return

  element.style.setProperty('--lock-x', `${50 + 50 * MathUtils.clamp(projected.x, -0.94, 0.94)}%`)
  element.style.setProperty('--lock-y', `${50 - 50 * MathUtils.clamp(projected.y, -0.94, 0.94)}%`)
}

export function Combat({ input, trackingHud, onTelemetry, onShot, onImpact, onShieldHit }: CombatProps) {
  const [classic, serpent, carrier] = useGLTF(fleetUrls)
  const fleet = useMemo(() => createFleet(classic.scene, serpent.scene, carrier.scene),
    [classic.scene, serpent.scene, carrier.scene])
  const simulated = useMemo(() => createSimulation(fleet), [fleet])
  const weapons = useMemo(createVegaWeapons, [])
  const arsenal = useMemo(createSpacerWeapons, [])
  const explosions = useMemo(createExplosionEffects, [])
  const fireLight = useRef<PointLight>(null)
  const impactLight = useRef<PointLight>(null)

  useLayoutEffect(() => () => disposeFleet(fleet), [fleet])
  useLayoutEffect(() => () => disposeVegaWeapons(weapons), [weapons])
  useLayoutEffect(() => () => disposeSpacerWeapons(arsenal), [arsenal])
  useLayoutEffect(() => () => disposeExplosionEffects(explosions), [explosions])

  useFrame(({ camera }, delta) => {
    const muzzleLight = fireLight.current
    const hitLight = impactLight.current
    if (!muzzleLight || !hitLight) return

    const sim = simulated
    const controls = input.current
    if (!controls.active && sim.shield > 0) return
    const dt = Math.min(delta, 0.05)
    const hadShieldEffect = controls.impactFlash > 0
    controls.impactFlash = Math.max(0, controls.impactFlash - delta / shieldFeedbackSeconds)
    if (sim.shield <= 0) {
      updateExplosions(explosions, dt)
      muzzleLight.intensity *= Math.exp(-dt * 28)
      hitLight.intensity *= Math.exp(-dt * 8)
      return
    }
    const weapon = controls.weapon
    for (const kind of weaponIds) {
      sim.cooldowns[kind] = Math.max(0, sim.cooldowns[kind] - dt)
    }
    sim.lastFlash = Math.max(0, sim.lastFlash - dt * 3.3)
    sim.pulseFlash *= Math.exp(-dt * 28)
    sim.impactFlash *= Math.exp(-dt * 8)
    sim.quietTime += dt

    camera.getWorldDirection(sim.cameraDirection)
    camera.getWorldPosition(sim.cameraPosition)
    camera.getWorldQuaternion(sim.cameraRotation)
    updateFleet(fleet, delta, dt, sim.cameraPosition)
    updateVegaWeapons(weapons, fleet, dt, sim.cameraPosition, sim.cameraDirection, controls.velocity)

    let telemetryDirty = hadShieldEffect && controls.impactFlash === 0
    if (weapons.frameDamage > 0) {
      sim.shield = Math.max(0, sim.shield - weapons.frameDamage)
      controls.impactFlash = 1
      controls.impactKind = weapons.damageKind
      sim.damageSequence += 1
      sim.shipInverse.copy(sim.cameraRotation).invert()
      controls.impactDirection.copy(weapons.damageDirection).applyQuaternion(sim.shipInverse)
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
      const origin = destroyed ? contact.object.position : position
      sim.impactFlash = destroyed ? 7 : 1.65
      hitLight.position.copy(origin)
      emitExplosion(explosions, origin, destroyed ? 1.18 : 0.82, destroyed)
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
    updateExplosions(explosions, dt)

    if (lockedContact) {
      sim.projected.copy(lockedContact.object.position).project(camera)
      if (trackingHud.current) positionTrackingHud(trackingHud.current, sim.projected)
    }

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
      if (target && target !== lockedContact) sim.projected.copy(target.object.position).project(camera)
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
        shieldHit: defeated ? 0 : controls.impactFlash,
        damageKind: controls.impactKind,
        damageSequence: sim.damageSequence,
        damageX: controls.impactDirection.x,
        damageY: controls.impactDirection.y,
        damageZ: controls.impactDirection.z,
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
      <primitive object={explosions.group} />
      <pointLight ref={fireLight} color="#62bfff" intensity={0} distance={5} />
      <pointLight ref={impactLight} color="#ff9a42" intensity={0} distance={26} />
    </>
  )
}
