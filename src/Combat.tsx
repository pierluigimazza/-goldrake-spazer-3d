import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import {
  AdditiveBlending, Color, DynamicDrawUsage, InstancedMesh, MathUtils,
  Object3D, PointLight, Quaternion, Vector3, type Camera,
} from 'three'
import type { FlightInputRef } from './flight'
import {
  createFleet, disposeFleet, fleetUrls, hitContact, hullCapacity, initialWaveSize, traceFleet, updateFleet,
  type VegaContact, type VegaFleet, type VegaStage, type VegaVariant,
} from './VegaFleet'

const pulseCapacity = 12
const sparkCapacity = 144
const cooldownSeconds = 0.24
const scanRange = 128
const up = new Vector3(0, 1, 0)
const pulseColor = new Color(0.28, 1.65, 3.1)
const haloColor = new Color(0.08, 0.55, 1.7)

export interface FlightTelemetry {
  range: number
  locked: boolean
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
}

export const initialTelemetry: FlightTelemetry = {
  range: 0,
  locked: false,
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
}

interface CombatProps {
  input: FlightInputRef
  onTelemetry: (telemetry: FlightTelemetry) => void
  onShot?: () => void
  onImpact?: (destroyed: boolean) => void
}

function createSimulation() {
  let seed = 1419

  return {
    telemetryClock: 0,
    lastLocked: false,
    lastStage: 'approach' as VegaStage,
    lastLaunched: 0,
    shots: 0,
    hits: 0,
    destroyed: 0,
    cooldown: 0,
    lastFlash: 0,
    hitDestroyed: false,
    pulseFlash: 0,
    impactFlash: 0,
    sparkCursor: 0,
    random: () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
      return seed / 4294967296
    },
    pulses: Array.from({ length: pulseCapacity }, () => ({
      position: new Vector3(),
      direction: new Vector3(),
      orientation: new Quaternion(),
      life: 0,
      distance: 0,
    })),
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
    muzzle: new Vector3(),
    aim: new Vector3(),
    end: new Vector3(),
    previous: new Vector3(),
    projected: new Vector3(),
    hit: { contact: null as VegaContact | null, fraction: 0 },
    fadedColor: new Color(),
  }
}

type Simulation = ReturnType<typeof createSimulation>

function closestInView(fleet: VegaFleet, camera: Camera, projected: Vector3) {
  let best: VegaContact | null = null
  let bestRank = Infinity
  for (const contact of fleet.contacts) {
    if (!contact.object.visible) continue

    projected.copy(contact.object.position).project(camera)
    if (projected.z < -1 || projected.z > 1) continue
    const rank = projected.x ** 2 + projected.y ** 2
    if (rank < bestRank) {
      best = contact
      bestRank = rank
    }
  }
  return best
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

function updatePulseMeshes(sim: Simulation, cores: InstancedMesh, halos: InstancedMesh) {
  let index = 0
  const transform = sim.transform

  for (const pulse of sim.pulses) {
    if (pulse.life <= 0) continue
    const length = Math.min(4.5, pulse.distance)
    transform.position.copy(pulse.position).addScaledVector(pulse.direction, -length * 0.5)
    transform.quaternion.copy(pulse.orientation)
    transform.scale.set(0.026, length, 0.026)
    transform.updateMatrix()
    cores.setMatrixAt(index, transform.matrix)
    transform.scale.set(0.095, length * 1.04, 0.095)
    transform.updateMatrix()
    halos.setMatrixAt(index, transform.matrix)
    index += 1
  }

  cores.count = index
  halos.count = index
  cores.instanceMatrix.needsUpdate = true
  halos.instanceMatrix.needsUpdate = true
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

export function Combat({ input, onTelemetry, onShot, onImpact }: CombatProps) {
  const [classic, serpent, carrier] = useGLTF(fleetUrls)
  const fleet = useMemo(() => createFleet(classic.scene, serpent.scene, carrier.scene),
    [classic.scene, serpent.scene, carrier.scene])
  const simulated = useMemo(createSimulation, [])
  const pulseCores = useRef<InstancedMesh>(null)
  const pulseHalos = useRef<InstancedMesh>(null)
  const sparks = useRef<InstancedMesh>(null)
  const fireLight = useRef<PointLight>(null)
  const impactLight = useRef<PointLight>(null)

  useLayoutEffect(() => {
    for (const mesh of [pulseCores.current, pulseHalos.current, sparks.current]) {
      if (mesh) {
        mesh.count = 0
        mesh.instanceMatrix.setUsage(DynamicDrawUsage)
      }
    }
    const sparkMesh = sparks.current
    if (sparkMesh) {
      // Allocate the color attribute before the first frame uses it.
      sparkMesh.setColorAt(sparkCapacity - 1, simulated.fadedColor)
      sparkMesh.instanceColor?.setUsage(DynamicDrawUsage)
    }
  }, [simulated])

  useLayoutEffect(() => () => disposeFleet(fleet), [fleet])

  useFrame(({ camera }, delta) => {
    if (!pulseCores.current || !pulseHalos.current || !sparks.current
      || !fireLight.current || !impactLight.current) return

    const sim = simulated
    const controls = input.current
    if (!controls.active) return
    const dt = Math.min(delta, 0.05)
    sim.cooldown = Math.max(0, sim.cooldown - dt)
    sim.lastFlash = Math.max(0, sim.lastFlash - dt * 3.3)
    sim.pulseFlash *= Math.exp(-dt * 28)
    sim.impactFlash *= Math.exp(-dt * 8)

    camera.getWorldDirection(sim.cameraDirection)
    camera.getWorldPosition(sim.cameraPosition)
    camera.getWorldQuaternion(sim.cameraRotation)
    updateFleet(fleet, delta, dt, sim.cameraPosition)
    sim.end.copy(sim.cameraPosition).addScaledVector(sim.cameraDirection, scanRange)
    traceFleet(sim.cameraPosition, sim.end, fleet, sim.hit)
    let lockedContact = sim.hit.contact

    let telemetryDirty = false
    const fireHeld = controls.keys.has('Space') || controls.firePointers.size > 0
    if (fleet.stage !== 'combat') {
      controls.fireQueued = false
    } else if (sim.cooldown === 0 && (controls.fireQueued || fireHeld)) {
      const pulse = sim.pulses.find((candidate) => candidate.life <= 0)
      if (pulse) {
        const muzzleX = sim.shots % 2 === 0 ? -0.74 : 0.74
        sim.muzzle.set(muzzleX, -0.46, -2.35).applyQuaternion(sim.cameraRotation).add(sim.cameraPosition)
        const aimed = lockedContact ?? closestInView(fleet, camera, sim.projected)
        const depth = aimed
          ? sim.aim.copy(aimed.object.position).sub(sim.cameraPosition).dot(sim.cameraDirection)
          : 28
        sim.aim.copy(sim.cameraPosition).addScaledVector(sim.cameraDirection, depth)
        pulse.position.copy(sim.muzzle)
        pulse.direction.copy(sim.aim).sub(pulse.position).normalize()
        pulse.orientation.setFromUnitVectors(up, pulse.direction)
        pulse.distance = 0
        pulse.life = 0.93
        sim.shots += 1
        controls.shotSequence += 1
        sim.cooldown = cooldownSeconds
        sim.pulseFlash = 1
        fireLight.current.position.copy(sim.muzzle)
        telemetryDirty = true
        onShot?.()
      }
      controls.fireQueued = false
    }

    for (const pulse of sim.pulses) {
      if (pulse.life <= 0) continue
      pulse.life -= dt
      if (pulse.life <= 0) continue
      const step = dt * 91
      sim.previous.copy(pulse.position)
      pulse.position.addScaledVector(pulse.direction, step)
      pulse.distance += step

      traceFleet(sim.previous, pulse.position, fleet, sim.hit)
      const { contact, fraction } = sim.hit
      if (!contact) continue

      pulse.life = 0
      sim.hits += 1
      sim.lastFlash = 1
      const destroyed = hitContact(fleet, contact)
      sim.hitDestroyed = destroyed
      sim.impactFlash = destroyed ? 5 : 2
      sim.previous.lerp(pulse.position, fraction)
      impactLight.current.position.copy(sim.previous)
      emitSparks(sim, sim.previous, destroyed)
      if (destroyed) {
        sim.destroyed += 1
        if (lockedContact === contact) {
          traceFleet(sim.cameraPosition, sim.end, fleet, sim.hit)
          lockedContact = sim.hit.contact
        }
      }
      telemetryDirty = true
      onImpact?.(destroyed)
    }

    fireLight.current.intensity = sim.pulseFlash * 14
    impactLight.current.intensity = sim.impactFlash * 18
    updatePulseMeshes(sim, pulseCores.current, pulseHalos.current)
    updateSparkMesh(sim, sparks.current, dt)

    const locked = lockedContact !== null
    sim.telemetryClock += dt
    if (sim.telemetryClock > 0.1 || telemetryDirty || locked !== sim.lastLocked
      || fleet.stage !== sim.lastStage || fleet.launched !== sim.lastLaunched) {
      sim.telemetryClock = 0
      sim.lastLocked = locked
      sim.lastStage = fleet.stage
      sim.lastLaunched = fleet.launched
      const target = fleet.stage === 'combat' ? lockedContact ?? closestInView(fleet, camera, sim.projected) : null
      if (target) sim.projected.copy(target.object.position).project(camera)
      onTelemetry({
        range: target ? Math.round(sim.cameraPosition.distanceTo(target.object.position)) : 0,
        locked,
        shots: sim.shots,
        hits: sim.hits,
        destroyed: sim.destroyed,
        contact: target !== null,
        integrity: target ? target.hull / hullCapacity : 0,
        cooldown: sim.cooldown / cooldownSeconds,
        hitFlash: sim.lastFlash,
        bearing: MathUtils.radToDeg(-camera.rotation.y),
        pitch: MathUtils.radToDeg(camera.rotation.x),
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
      })
    }
  })

  return (
    <>
      <primitive object={fleet.group} />
      <instancedMesh ref={pulseCores} args={[undefined, undefined, pulseCapacity]} frustumCulled={false}>
        <cylinderGeometry args={[0.7, 1, 1, 7]} />
        <meshBasicMaterial color={pulseColor} toneMapped={false} />
      </instancedMesh>
      <instancedMesh ref={pulseHalos} args={[undefined, undefined, pulseCapacity]} frustumCulled={false}>
        <cylinderGeometry args={[0.7, 1, 1, 8]} />
        <meshBasicMaterial color={haloColor} transparent opacity={0.37} depthWrite={false}
          blending={AdditiveBlending} toneMapped={false} />
      </instancedMesh>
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
