import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import {
  AdditiveBlending, Color, DynamicDrawUsage, Group, InstancedMesh, MathUtils,
  Mesh, Object3D, PointLight, Quaternion, Raycaster, Vector3, type Intersection,
} from 'three'
import type { FlightInputRef } from './flight'

const vegaUrl = `${import.meta.env.BASE_URL}models/vega.glb?v=2`
const pulseCapacity = 12
const sparkCapacity = 144
const cooldownSeconds = 0.24
const hullCapacity = 3
const engagementDistance = 25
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
}

export const initialTelemetry: FlightTelemetry = {
  range: engagementDistance,
  locked: false,
  shots: 0,
  hits: 0,
  destroyed: 0,
  contact: true,
  integrity: 1,
  cooldown: 0,
  hitFlash: 0,
  bearing: 0,
  pitch: 0,
  targetX: 0,
  targetY: 0,
  targetVisible: false,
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
    elapsed: 0,
    telemetryClock: 0,
    hull: hullCapacity,
    lastLocked: false,
    shots: 0,
    hits: 0,
    destroyed: 0,
    cooldown: 0,
    recovery: 0,
    lastFlash: 0,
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
    targetRay: new Raycaster(),
    targetIntersections: [] as Intersection[],
    fadedColor: new Color(),
  }
}

type Simulation = ReturnType<typeof createSimulation>

function traceTarget(
  start: Vector3,
  end: Vector3,
  target: Object3D,
  sim: Simulation,
) {
  const { targetRay, targetIntersections } = sim
  const direction = targetRay.ray.direction.subVectors(end, start)
  const length = direction.length()
  if (length < 0.00001) return -1
  targetRay.ray.origin.copy(start)
  direction.multiplyScalar(1 / length)
  targetRay.far = length

  // Test the swept pulse against the disc and fins as seen from the cockpit.
  targetRay.intersectObject(target, true, targetIntersections)
  const firstHit = targetIntersections[0]
  targetIntersections.length = 0
  return firstHit ? firstHit.distance / length : -1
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
  const { scene } = useGLTF(vegaUrl)
  const simulated = useMemo(createSimulation, [])
  const target = useRef<Group>(null)
  const pulseCores = useRef<InstancedMesh>(null)
  const pulseHalos = useRef<InstancedMesh>(null)
  const sparks = useRef<InstancedMesh>(null)
  const fireLight = useRef<PointLight>(null)
  const impactLight = useRef<PointLight>(null)

  useLayoutEffect(() => {
    scene.traverse((node) => {
      if (node instanceof Mesh) {
        node.castShadow = true
        node.receiveShadow = true
        node.geometry.computeBoundingBox()
      }
    })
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
  }, [scene, simulated])

  useFrame(({ camera }, delta) => {
    const drone = target.current
    if (!drone || !pulseCores.current || !pulseHalos.current || !sparks.current
      || !fireLight.current || !impactLight.current) return

    const sim = simulated
    const controls = input.current
    if (controls.started && !controls.active) return
    const dt = Math.min(delta, 0.05)
    sim.elapsed += dt
    sim.cooldown = Math.max(0, sim.cooldown - dt)
    sim.lastFlash = Math.max(0, sim.lastFlash - dt * 3.3)
    sim.pulseFlash *= Math.exp(-dt * 28)
    sim.impactFlash *= Math.exp(-dt * 8)
    sim.recovery = Math.max(0, sim.recovery - dt)

    if (sim.hull === 0 && sim.recovery === 0) {
      sim.hull = hullCapacity
      drone.scale.setScalar(0.72)
    }

    const time = sim.elapsed
    drone.position.set(
      0.45 + Math.sin(time * 0.44) * 2.05,
      0.46 + Math.sin(time * 0.6) * 0.42,
      -engagementDistance + Math.sin(time * 0.32) * 1.8,
    )
    drone.rotation.set(
      0.57 + Math.sin(time * 0.65) * 0.12,
      -0.52 + Math.sin(time * 0.46) * 0.82,
      -0.08 + Math.sin(time * 0.75) * 0.14,
      'YXZ',
    )
    drone.scale.setScalar(MathUtils.damp(drone.scale.x, 1, 3.4, dt))
    drone.updateMatrixWorld(true)

    camera.getWorldDirection(sim.cameraDirection)
    camera.getWorldPosition(sim.cameraPosition)
    camera.getWorldQuaternion(sim.cameraRotation)

    let telemetryDirty = false
    const fireHeld = controls.keys.has('Space') || controls.firePointers.size > 0
    if (controls.active && sim.cooldown === 0 && (controls.fireQueued || fireHeld)) {
      const pulse = sim.pulses.find((candidate) => candidate.life <= 0)
      if (pulse) {
        const muzzleX = sim.shots % 2 === 0 ? -0.74 : 0.74
        sim.muzzle.set(muzzleX, -0.46, -2.35).applyQuaternion(sim.cameraRotation).add(sim.cameraPosition)
        const depth = sim.aim.copy(drone.position).sub(sim.cameraPosition).dot(sim.cameraDirection)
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

      const collision = sim.hull > 0
        ? traceTarget(sim.previous, pulse.position, drone, sim) : -1
      if (collision < 0) continue

      pulse.life = 0
      sim.hull -= 1
      sim.hits += 1
      sim.lastFlash = 1
      const destroyed = sim.hull === 0
      sim.impactFlash = destroyed ? 5 : 2
      sim.previous.lerp(pulse.position, collision)
      impactLight.current.position.copy(sim.previous)
      emitSparks(sim, sim.previous, destroyed)
      if (destroyed) {
        sim.destroyed += 1
        sim.recovery = 2.85
      }
      telemetryDirty = true
      onImpact?.(destroyed)
    }

    drone.visible = sim.hull > 0
    fireLight.current.intensity = sim.pulseFlash * 14
    impactLight.current.intensity = sim.impactFlash * 18
    updatePulseMeshes(sim, pulseCores.current, pulseHalos.current)
    updateSparkMesh(sim, sparks.current, dt)

    const contact = sim.hull > 0
    sim.end.copy(sim.cameraPosition).addScaledVector(sim.cameraDirection, 130)
    const locked = contact && traceTarget(sim.cameraPosition, sim.end, drone, sim) >= 0
    sim.telemetryClock += dt
    if (sim.telemetryClock > 0.1 || telemetryDirty || locked !== sim.lastLocked) {
      sim.telemetryClock = 0
      sim.lastLocked = locked
      sim.projected.copy(drone.position).project(camera)
      onTelemetry({
        range: contact ? Math.round(sim.cameraPosition.distanceTo(drone.position)) : 0,
        locked,
        shots: sim.shots,
        hits: sim.hits,
        destroyed: sim.destroyed,
        contact,
        integrity: sim.hull / hullCapacity,
        cooldown: sim.cooldown / cooldownSeconds,
        hitFlash: sim.lastFlash,
        bearing: MathUtils.radToDeg(-camera.rotation.y),
        pitch: MathUtils.radToDeg(camera.rotation.x),
        targetX: sim.projected.x,
        targetY: sim.projected.y,
        targetVisible: contact && Math.abs(sim.projected.x) < 1 && Math.abs(sim.projected.y) < 1
          && sim.projected.z >= -1 && sim.projected.z <= 1,
      })
    }
  })

  return (
    <>
      <group ref={target} position={[0.45, 0.46, -engagementDistance]}>
        <primitive object={scene} />
      </group>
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
