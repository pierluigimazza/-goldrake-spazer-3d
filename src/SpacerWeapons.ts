import {
  AdditiveBlending, CatmullRomCurve3, Color, CylinderGeometry, DynamicDrawUsage, ExtrudeGeometry,
  Group, InstancedMesh, LatheGeometry, MeshBasicMaterial, MeshStandardMaterial, Object3D,
  Quaternion, Shape, TubeGeometry, Vector2, Vector3, type BufferGeometry, type Material,
} from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { traceFleet, type VegaContact, type VegaFleet } from './VegaFleet'

export const weaponIds = ['disintegrator', 'blade', 'missile'] as const
export type SpacerWeapon = typeof weaponIds[number]

export const weaponSpecs = {
  disintegrator: { label: 'Disintegratori', cooldown: 0.24, damage: 1, speed: 124, lifetime: 1.04 },
  blade: { label: 'Lame rotanti', cooldown: 0.84, damage: 2, speed: 78, lifetime: 1.59 },
  missile: { label: 'Missili perforanti', cooldown: 1.60, damage: 3, speed: 60, lifetime: 2.27 },
} satisfies Record<SpacerWeapon, {
  label: string; cooldown: number; damage: number; speed: number; lifetime: number
}>

const capacity = { disintegrator: 7, blade: 3, missile: 3 }
const exhaustSamples = 11
const projectileAxis = new Vector3(0, 1, 0)
const bladeOffsets = [
  new Vector3(0.43, 0, 0), new Vector3(-0.43, 0, 0),
  new Vector3(0, 0, 0.43), new Vector3(0, 0, -0.43),
]
const cyanExhaust = new Color(0.20, 1.28, 3.1)
const hotExhaust = new Color(3.2, 1.76, 0.58)

function projectile() {
  return {
    position: new Vector3(),
    previous: new Vector3(),
    direction: new Vector3(),
    attitude: new Quaternion(),
    age: 0,
    life: 0,
    distance: 0,
    target: null as VegaContact | null,
    exhaust: Array.from({ length: exhaustSamples }, () => new Vector3()),
    exhaustIndex: 0,
    exhaustCount: 0,
    exhaustClock: 0,
  }
}

type Projectile = ReturnType<typeof projectile>

function makeDraw(group: Group, geometry: BufferGeometry, material: Material, slots: number, name: string) {
  const draw = new InstancedMesh(geometry, material, slots)
  draw.name = name
  draw.count = 0
  draw.frustumCulled = false
  draw.instanceMatrix.setUsage(DynamicDrawUsage)
  group.add(draw)
  return draw
}

function glow(color: Color, opacity: number) {
  return new MeshBasicMaterial({
    color, opacity, transparent: true, depthWrite: false, blending: AdditiveBlending, toneMapped: false,
  })
}

function lathe(points: [number, number][], segments = 32) {
  return new LatheGeometry(points.map(([radius, height]) => new Vector2(radius, height)), segments)
}

function bladeTeeth() {
  const tooth = new Shape()
  tooth.moveTo(0.27, -0.063)
  tooth.quadraticCurveTo(0.36, -0.098, 0.44, -0.052)
  tooth.lineTo(0.57, 0.09)
  tooth.quadraticCurveTo(0.43, 0.063, 0.33, 0.1)
  tooth.closePath()
  const wedge = new ExtrudeGeometry(tooth, { depth: 0.038, bevelSize: 0.012, bevelThickness: 0.008, bevelSegments: 1 })
  wedge.rotateX(-Math.PI / 2).translate(0, -0.019, 0)
  const teeth = Array.from({ length: 10 }, (_, index) => wedge.clone().rotateY(index * Math.PI / 5))
  const complete = mergeGeometries(teeth)
  wedge.dispose()
  for (const piece of teeth) piece.dispose()
  return complete
}

function drillSpiral() {
  const helix = Array.from({ length: 33 }, (_, index) => {
    const progress = index / 32
    const radius = 0.158 * (1 - 0.93 * progress)
    const turn = progress * Math.PI * 4.5
    return new Vector3(radius * Math.cos(turn), 0.18 + progress * 0.63, radius * Math.sin(turn))
  })
  return new TubeGeometry(new CatmullRomCurve3(helix), 40, 0.014, 6, false)
}

export function createSpacerWeapons() {
  const group = new Group()
  group.name = 'Armi dello Spacer'
  const streak = new CylinderGeometry(0.61, 0.96, 1, 7)
  const beamCores = makeDraw(group, streak,
    new MeshBasicMaterial({ color: new Color(0.65, 1.88, 3.25), toneMapped: false }), capacity.disintegrator * 2, 'SpacerDisintegratori')
  const beamHalos = makeDraw(group, streak,
    glow(new Color(0.12, 0.85, 2.6), 0.42), capacity.disintegrator * 2, 'SpacerAloniDisintegratori')
  const bladeRims = makeDraw(group, lathe([
    [0, -0.062], [0.19, -0.062], [0.31, -0.116], [0.39, -0.065], [0.415, -0.023],
    [0.415, 0.03], [0.35, 0.096], [0.305, 0.095], [0.224, 0.029], [0, 0.029],
  ]), new MeshStandardMaterial({ color: '#b5242e', metalness: 0.66, roughness: 0.29,
    emissive: '#ab2134', emissiveIntensity: 0.55 }), capacity.blade, 'SpacerCorpiLame')
  const bladeHubs = makeDraw(group, lathe([
    [0, -0.087], [0.18, -0.087], [0.222, -0.037], [0.222, 0.065], [0.19, 0.10], [0, 0.10],
  ]), new MeshStandardMaterial({ color: '#384657', metalness: 0.74, roughness: 0.34,
    emissive: '#0f253e', emissiveIntensity: 0.8 }), capacity.blade, 'SpacerMozziLame')
  const bladeEdges = makeDraw(group, bladeTeeth(), new MeshStandardMaterial({ color: '#e1e9fa', metalness: 0.69,
    roughness: 0.24, emissive: '#9eabbf', emissiveIntensity: 0.33 }), capacity.blade, 'SpacerDentiLame')
  const bladeWakes = makeDraw(group, streak, glow(new Color(2.7, 0.22, 0.48), 0.3), capacity.blade, 'SpacerScieLame')
  const missileBodies = makeDraw(group, lathe([
    [0, -0.73], [0.098, -0.73], [0.139, -0.64], [0.139, -0.56], [0.183, -0.51],
    [0.148, -0.45], [0.185, -0.36], [0.155, -0.27], [0.183, -0.18], [0.171, 0.11],
    [0.158, 0.18], [0.122, 0.38], [0.081, 0.58], [0.037, 0.75], [0.0, 0.84],
  ], 20), new MeshStandardMaterial({ color: '#a0a9b5', metalness: 0.75, roughness: 0.33,
    emissive: '#33445e', emissiveIntensity: 0.8 }), capacity.missile, 'SpacerMissiliPerforanti')
  const missileDrills = makeDraw(group, drillSpiral(), new MeshStandardMaterial({ color: '#e1aa72', metalness: 0.53,
    roughness: 0.28, emissive: '#ad5f25', emissiveIntensity: 0.65 }), capacity.missile, 'SpacerSpiraliMissili')
  const missileTrails = makeDraw(group, streak, glow(new Color(1, 1, 1), 0.60),
    capacity.missile * exhaustSamples, 'SpacerScieMissili')
  missileTrails.setColorAt(0, hotExhaust)
  const pools = {
    disintegrator: Array.from({ length: capacity.disintegrator }, projectile),
    blade: Array.from({ length: capacity.blade }, projectile),
    missile: Array.from({ length: capacity.missile }, projectile),
  }

  return {
    group, pools, beamCores, beamHalos, bladeRims, bladeHubs, bladeEdges, bladeWakes,
    missileBodies, missileDrills, missileTrails,
    draws: [beamCores, beamHalos, bladeRims, bladeHubs, bladeEdges, bladeWakes, missileBodies, missileDrills, missileTrails],
    transform: new Object3D(),
    turn: new Quaternion(),
    identity: new Quaternion(),
    side: new Vector3(),
    aim: new Vector3(),
    offset: new Vector3(),
    segmentStart: new Vector3(),
    segmentEnd: new Vector3(),
    impactPosition: new Vector3(),
    hitOffset: new Vector3(),
    hit: { contact: null as VegaContact | null, fraction: 0 },
    faded: new Color(),
  }
}

export type SpacerWeapons = ReturnType<typeof createSpacerWeapons>

export function fireSpacerWeapon(
  weapons: SpacerWeapons, kind: SpacerWeapon, muzzle: Vector3, direction: Vector3, target: VegaContact | null,
) {
  const projectile = weapons.pools[kind].find(shot => shot.life <= 0)
  if (!projectile || direction.lengthSq() < 0.00001) return false

  projectile.position.copy(muzzle)
  projectile.previous.copy(muzzle)
  projectile.direction.copy(direction).normalize()
  projectile.attitude.setFromUnitVectors(projectileAxis, projectile.direction)
  projectile.age = projectile.distance = 0
  projectile.life = weaponSpecs[kind].lifetime
  projectile.target = kind === 'missile' ? target : null
  if (kind === 'missile') {
    projectile.exhaustIndex = projectile.exhaustClock = 0
    projectile.exhaustCount = 1
    projectile.exhaust[0].copy(muzzle)
  }
  return true
}

function steerMissile(weapons: SpacerWeapons, shot: Projectile, dt: number) {
  if (!shot.target?.object.visible || shot.age > 1.85) return

  const aim = weapons.aim.copy(shot.target.object.position).sub(shot.position).normalize()
  if (aim.dot(shot.direction) < -0.2) return

  // An in-game assist nudges a launched missile toward its original target.
  const turn = weapons.turn.setFromUnitVectors(shot.direction, aim)
  turn.rotateTowards(weapons.identity, Math.max(0, turn.angleTo(weapons.identity) - 2.32 * dt))
  shot.direction.applyQuaternion(turn).normalize()
  shot.attitude.setFromUnitVectors(projectileAxis, shot.direction)
}

function recordExhaust(shot: Projectile, dt: number) {
  shot.exhaustClock += dt
  if (shot.exhaustClock < 0.038) return

  shot.exhaustClock %= 0.038
  shot.exhaustIndex = (shot.exhaustIndex + 1) % exhaustSamples
  shot.exhaustCount = Math.min(shot.exhaustCount + 1, exhaustSamples)
  shot.exhaust[shot.exhaustIndex].copy(shot.position)
}

function traceProjectile(weapons: SpacerWeapons, fleet: VegaFleet, shot: Projectile, kind: SpacerWeapon) {
  traceFleet(shot.previous, shot.position, fleet, weapons.hit)
  let { contact, fraction } = weapons.hit
  if (!contact) fraction = Infinity
  weapons.hitOffset.set(0, 0, 0)

  if (kind === 'blade') {
    // Sample the blade's cutting edge across its swept flight path as well as the hub.
    for (const radial of bladeOffsets) {
      const offset = weapons.offset.copy(radial).applyQuaternion(shot.attitude)
      const start = weapons.segmentStart.copy(shot.previous).add(offset)
      const end = weapons.segmentEnd.copy(shot.position).add(offset)
      traceFleet(start, end, fleet, weapons.hit)
      if (weapons.hit.contact && weapons.hit.fraction < fraction) {
        contact = weapons.hit.contact
        fraction = weapons.hit.fraction
        weapons.hitOffset.copy(offset)
      }
    }
  }

  if (contact) weapons.impactPosition.copy(shot.previous).lerp(shot.position, fraction).add(weapons.hitOffset)
  return contact
}

function setCount(draw: InstancedMesh, count: number) {
  draw.count = count
  if (count === 0) return

  draw.instanceMatrix.needsUpdate = true
  if (draw.instanceColor) draw.instanceColor.needsUpdate = true
}

function drawBeams(weapons: SpacerWeapons) {
  const { transform, beamCores, beamHalos } = weapons
  let count = 0
  for (const shot of weapons.pools.disintegrator) {
    if (shot.life <= 0) continue

    const length = Math.min(4.5, shot.distance)
    const side = weapons.side.set(1, 0, 0).applyQuaternion(shot.attitude)
    transform.quaternion.copy(shot.attitude)
    for (const spacing of [-0.059, 0.059]) {
      transform.position.copy(shot.position).addScaledVector(shot.direction, -0.5 * length).addScaledVector(side, spacing)
      transform.scale.set(0.032, length, 0.032)
      transform.updateMatrix()
      beamCores.setMatrixAt(count, transform.matrix)
      transform.scale.set(0.088, length * 1.02, 0.088)
      transform.updateMatrix()
      beamHalos.setMatrixAt(count, transform.matrix)
      count += 1
    }
  }
  setCount(beamCores, count)
  setCount(beamHalos, count)
}

function drawBlades(weapons: SpacerWeapons) {
  const { transform, bladeRims, bladeHubs, bladeEdges, bladeWakes } = weapons
  let count = 0
  for (const shot of weapons.pools.blade) {
    if (shot.life <= 0) continue

    transform.position.copy(shot.position)
    transform.quaternion.copy(shot.attitude).multiply(weapons.turn.setFromAxisAngle(projectileAxis, shot.age * 29))
    transform.scale.setScalar(1)
    transform.updateMatrix()
    bladeRims.setMatrixAt(count, transform.matrix)
    bladeHubs.setMatrixAt(count, transform.matrix)
    bladeEdges.setMatrixAt(count, transform.matrix)

    const length = Math.min(1.75, shot.distance)
    transform.position.addScaledVector(shot.direction, -length * 0.5)
    transform.scale.set(0.35, length, 0.35)
    transform.updateMatrix()
    bladeWakes.setMatrixAt(count, transform.matrix)
    count += 1
  }

  for (const draw of [bladeRims, bladeHubs, bladeEdges, bladeWakes]) setCount(draw, count)
}

function drawMissiles(weapons: SpacerWeapons) {
  const { transform, missileBodies, missileDrills, missileTrails } = weapons
  let count = 0
  let trails = 0
  for (const shot of weapons.pools.missile) {
    if (shot.life <= 0) continue

    transform.position.copy(shot.position)
    transform.quaternion.copy(shot.attitude).multiply(weapons.turn.setFromAxisAngle(projectileAxis, shot.age * 34))
    transform.scale.setScalar(1)
    transform.updateMatrix()
    missileBodies.setMatrixAt(count, transform.matrix)
    missileDrills.setMatrixAt(count, transform.matrix)
    count += 1

    let newer = weapons.segmentStart.copy(shot.position).addScaledVector(shot.direction, -0.69)
    for (let index = 0; index < shot.exhaustCount; index += 1) {
      const older = shot.exhaust[(shot.exhaustIndex - index + exhaustSamples) % exhaustSamples]
      const segment = weapons.aim.copy(newer).sub(older)
      const length = segment.length()
      if (length > 0.025 && segment.dot(shot.direction) > 0) {
        const heat = 1 - index / exhaustSamples
        const thickness = 0.029 + heat * 0.085
        transform.position.copy(older).lerp(newer, 0.5)
        transform.quaternion.setFromUnitVectors(projectileAxis, segment.multiplyScalar(1 / length))
        transform.scale.set(thickness, length + 0.025, thickness)
        transform.updateMatrix()
        missileTrails.setMatrixAt(trails, transform.matrix)
        missileTrails.setColorAt(trails,
          weapons.faded.copy(cyanExhaust).lerp(hotExhaust, heat ** 10).multiplyScalar(heat ** 1.1))
        trails += 1
      }
      if (segment.dot(shot.direction) > 0) newer = older
    }
  }
  setCount(missileBodies, count)
  setCount(missileDrills, count)
  setCount(missileTrails, trails)
}

export function updateSpacerWeapons(
  weapons: SpacerWeapons, fleet: VegaFleet, dt: number,
  onHit: (contact: VegaContact, position: Vector3, weapon: SpacerWeapon) => void,
) {
  for (const kind of weaponIds) {
    const speed = weaponSpecs[kind].speed
    for (const shot of weapons.pools[kind]) {
      if (shot.life <= 0) continue

      const step = Math.min(dt, shot.life)
      shot.life -= step
      shot.age += step
      if (kind === 'missile') steerMissile(weapons, shot, step)
      shot.previous.copy(shot.position)
      shot.position.addScaledVector(shot.direction, step * speed)
      shot.distance += step * speed
      if (kind === 'missile') recordExhaust(shot, step)

      const contact = traceProjectile(weapons, fleet, shot, kind)
      if (contact) {
        shot.life = 0
        onHit(contact, weapons.impactPosition, kind)
      }
      if (shot.life <= 0) shot.target = null
    }
  }
  drawBeams(weapons)
  drawBlades(weapons)
  drawMissiles(weapons)
}

export function clearSpacerWeapons(weapons: SpacerWeapons) {
  for (const kind of weaponIds) {
    for (const shot of weapons.pools[kind]) {
      shot.life = 0
      shot.target = null
    }
  }
  for (const draw of weapons.draws) draw.count = 0
}

export function disposeSpacerWeapons(weapons: SpacerWeapons) {
  const geometries = new Set<BufferGeometry>()
  for (const draw of weapons.draws) {
    draw.dispose()
    geometries.add(draw.geometry)
    draw.material.dispose()
  }
  for (const geometry of geometries) geometry.dispose()
}
