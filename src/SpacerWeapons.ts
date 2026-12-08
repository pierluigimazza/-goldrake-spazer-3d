import {
  AdditiveBlending, BoxGeometry, CatmullRomCurve3, Color, CylinderGeometry, DynamicDrawUsage, ExtrudeGeometry,
  Group, InstancedMesh, LatheGeometry, MathUtils, MeshBasicMaterial, MeshStandardMaterial, Object3D,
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
const missileOutlet = -2.91
const drillBase = -0.62
const drillLength = 1.26
const projectileAxis = new Vector3(0, 1, 0)
const ejectionAxis = new Vector3(0, 0, 1)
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

function drillRadius(progress: number) {
  return 0.239 * (1 - progress) ** 0.75
}

function drillHead() {
  const taper = Array.from({ length: 13 }, (_, index): [number, number] => {
    const progress = index / 12
    return [drillRadius(progress), drillBase + progress * drillLength]
  })
  return lathe([[0, -0.78], [0.216, -0.78], ...taper], 28)
}

function drillSpiral() {
  const helix = Array.from({ length: 57 }, (_, index) => {
    const progress = 0.04 + index / 56 * 0.89
    const radius = drillRadius(progress) + 0.010
    const turn = progress * Math.PI * 6.5
    return new Vector3(radius * Math.cos(turn), drillBase + progress * drillLength, radius * Math.sin(turn))
  })
  return new TubeGeometry(new CatmullRomCurve3(helix), 62, 0.023, 6, false)
}

function missileFins() {
  const outline = new Shape()
  outline.moveTo(0.218, -1.55)
  outline.lineTo(0.425, -2.00)
  outline.lineTo(0.576, -2.09)
  outline.lineTo(0.666, -2.47)
  outline.lineTo(0.560, -2.64)
  outline.lineTo(0.224, -2.62)
  outline.closePath()
  const blank = new ExtrudeGeometry(outline, { depth: 0.044, bevelSize: 0.013, bevelThickness: 0.012, bevelSegments: 1 })
  blank.translate(0, 0, -0.022)
  const fins = Array.from({ length: 4 }, (_, index) => blank.clone().rotateY(Math.PI * (index * 0.5 + 0.25)))
  const assembled = mergeGeometries(fins)
  blank.dispose()
  for (const fin of fins) fin.dispose()
  return assembled
}

function missilePanels() {
  const sleeves = lathe([
    [0.219, -2.69], [0.238, -2.66], [0.242, -2.62], [0.242, -2.47], [0.217, -2.44],
    [0.217, -1.99], [0.253, -1.97], [0.253, -1.90], [0.217, -1.88],
    [0.217, -1.21], [0.253, -1.19], [0.253, -1.14], [0.217, -1.12],
    [0.217, -0.88], [0.253, -0.86], [0.253, -0.73], [0.218, -0.69],
  ], 28)
  const rails = Array.from({ length: 4 }, (_, index) => new BoxGeometry(0.022, 0.56, 0.077)
    .translate(0.24, -1.55, 0).rotateY(index * Math.PI * 0.5))
  const assembled = mergeGeometries([sleeves, ...rails])
  sleeves.dispose()
  for (const rail of rails) rail.dispose()
  return assembled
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
    [0, -2.72], [0.176, -2.72], [0.228, -2.60], [0.241, -2.43], [0.241, -0.92],
    [0.245, -0.86], [0.245, -0.76], [0.226, -0.68], [0, -0.68],
  ], 28), new MeshStandardMaterial({ color: '#c4ccd6', metalness: 0.61, roughness: 0.31,
    emissive: '#526b82', emissiveIntensity: 0.50 }), capacity.missile, 'SpacerMissiliPerforanti')
  const missileBands = makeDraw(group, missilePanels(), new MeshStandardMaterial({ color: '#303a4d', metalness: 0.58,
    roughness: 0.37, emissive: '#284262', emissiveIntensity: 0.65 }), capacity.missile, 'SpacerPannelliMissili')
  const missileTail = makeDraw(group, missileFins(), new MeshStandardMaterial({ color: '#cf3645', metalness: 0.46,
    roughness: 0.33, emissive: '#8b2332', emissiveIntensity: 0.75 }), capacity.missile, 'SpacerAletteMissili')
  const missileHead = makeDraw(group, drillHead(), new MeshStandardMaterial({ color: '#c49362', metalness: 0.69,
    roughness: 0.31, emissive: '#986449', emissiveIntensity: 0.40 }), capacity.missile, 'SpacerTestateMissili')
  const missileDrills = makeDraw(group, drillSpiral(), new MeshStandardMaterial({ color: '#f1c98e', metalness: 0.68,
    roughness: 0.26, emissive: '#c78a48', emissiveIntensity: 0.65 }), capacity.missile, 'SpacerSpiraliMissili')
  const missileNozzle = makeDraw(group, lathe([
    [0.092, -2.74], [0.132, missileOutlet + 0.015], [0.163, missileOutlet], [0.191, missileOutlet + 0.02],
    [0.205, -2.83], [0.206, -2.76], [0.180, -2.68], [0.125, -2.64],
  ], 24), new MeshStandardMaterial({ color: '#454958', metalness: 0.78, roughness: 0.31,
    emissive: '#424e6b', emissiveIntensity: 0.72 }), capacity.missile, 'SpacerUgelliMissili')
  const missileCore = makeDraw(group, lathe([
    [0, -2.81], [0.077, -2.81], [0.115, -2.88], [0.128, -2.88], [0.088, -2.81],
  ], 24), new MeshBasicMaterial({ color: new Color(0.28, 1.46, 2.8), toneMapped: false }), capacity.missile, 'SpacerNucleiMissili')
  const missileShell = [missileBodies, missileBands, missileTail, missileNozzle, missileCore]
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
    missileBodies, missileHead, missileDrills, missileShell, missileTrails,
    draws: [beamCores, beamHalos, bladeRims, bladeHubs, bladeEdges, bladeWakes,
      ...missileShell, missileHead, missileDrills, missileTrails],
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
    projectile.exhaustIndex = projectile.exhaustClock = projectile.exhaustCount = 0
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
}

function poseMissile(weapons: SpacerWeapons, shot: Projectile) {
  // The missile clears the launcher at a visible angle before settling onto its flight path.
  const ejection = MathUtils.degToRad(28) * (1 - MathUtils.smoothstep(shot.age, 0.045, 0.30))
  shot.attitude.setFromUnitVectors(projectileAxis, shot.direction)
    .multiply(weapons.turn.setFromAxisAngle(ejectionAxis, ejection))
}

function nozzlePosition(shot: Projectile, point: Vector3) {
  return point.set(0, missileOutlet, 0).applyQuaternion(shot.attitude).add(shot.position)
}

function recordExhaust(shot: Projectile, dt: number) {
  if (shot.distance < -missileOutlet) return

  shot.exhaustClock += dt
  if (shot.exhaustClock < 0.038) return

  shot.exhaustClock %= 0.038
  shot.exhaustIndex = (shot.exhaustIndex + 1) % exhaustSamples
  shot.exhaustCount = Math.min(shot.exhaustCount + 1, exhaustSamples)
  nozzlePosition(shot, shot.exhaust[shot.exhaustIndex])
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
  const { transform, missileShell, missileHead, missileDrills, missileTrails } = weapons
  let count = 0
  let trails = 0
  for (const shot of weapons.pools.missile) {
    if (shot.life <= 0) continue

    transform.position.copy(shot.position)
    transform.quaternion.copy(shot.attitude).multiply(weapons.turn.setFromAxisAngle(projectileAxis, shot.age * 0.85))
    transform.scale.setScalar(1)
    transform.updateMatrix()
    for (const draw of missileShell) draw.setMatrixAt(count, transform.matrix)

    transform.quaternion.multiply(weapons.turn.setFromAxisAngle(projectileAxis, shot.age * 29))
    transform.updateMatrix()
    missileHead.setMatrixAt(count, transform.matrix)
    missileDrills.setMatrixAt(count, transform.matrix)
    count += 1

    let newer = nozzlePosition(shot, weapons.segmentStart)
    for (let index = 0; index < shot.exhaustCount; index += 1) {
      const older = shot.exhaust[(shot.exhaustIndex - index + exhaustSamples) % exhaustSamples]
      const segment = weapons.aim.copy(newer).sub(older)
      const length = segment.length()
      if (length > 0.025) {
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
      newer = older
    }
  }
  for (const draw of missileShell) setCount(draw, count)
  setCount(missileHead, count)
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
      if (kind === 'missile') {
        poseMissile(weapons, shot)
        recordExhaust(shot, step)
      }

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
