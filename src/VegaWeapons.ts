import {
  AdditiveBlending, Color, CylinderGeometry, DynamicDrawUsage, Group, InstancedMesh, LatheGeometry,
  MathUtils, MeshBasicMaterial, MeshStandardMaterial, Object3D, Quaternion, SphereGeometry, Vector2, Vector3,
  type BufferGeometry,
} from 'three'
import { beginAttack, type VegaAttack, type VegaContact, type VegaFleet } from './VegaFleet'

const laserCapacity = 12
const missileCapacity = 4
const trailSamples = 13
const windupSeconds = 0.72
const laserSpeed = 58
const missileSpeed = 15
const shipRadius = 1.13
const up = new Vector3(0, 1, 0)
const noseAxis = new Vector3(0, 0, 1)
const sideAxis = new Vector3(1, 0, 0)
const exhaustHot = new Color(3.2, 0.95, 0.23)

function projectile() {
  return {
    position: new Vector3(),
    previous: new Vector3(),
    direction: new Vector3(),
    orientation: new Quaternion(),
    age: 0,
    life: 0,
    distance: 0,
    speed: 0,
  }
}

function missile() {
  return {
    ...projectile(),
    trail: Array.from({ length: trailSamples }, () => new Vector3()),
    trailIndex: 0,
    trailCount: 0,
    trailClock: 0,
  }
}

function makeDraw(group: Group, mesh: InstancedMesh, name: string) {
  mesh.name = name
  mesh.count = 0
  mesh.frustumCulled = false
  mesh.instanceMatrix.setUsage(DynamicDrawUsage)
  group.add(mesh)
  return mesh
}

function glow(color: Color, opacity: number) {
  return new MeshBasicMaterial({
    color, opacity, transparent: true, depthWrite: false, blending: AdditiveBlending, toneMapped: false,
  })
}

export function createVegaWeapons() {
  const group = new Group()
  group.name = 'VegaArmi'
  const totals = { laserSalvos: 0, missileLaunches: 0, laserHits: 0, missileHits: 0 }
  group.userData = totals

  const beam = new CylinderGeometry(0.82, 1, 1, 7)
  const laserCores = makeDraw(group, new InstancedMesh(beam,
    new MeshBasicMaterial({ color: new Color(3.25, 0.23, 0.74), toneMapped: false }), laserCapacity), 'VegaLaserCores')
  const laserHalos = makeDraw(group, new InstancedMesh(beam,
    glow(new Color(2.35, 0.075, 0.55), 0.36), laserCapacity), 'VegaLaserHalos')
  const profile = [
    new Vector2(0, -0.56), new Vector2(0.072, -0.56), new Vector2(0.092, -0.48),
    new Vector2(0.092, -0.39), new Vector2(0.11, -0.36), new Vector2(0.097, -0.25),
    new Vector2(0.097, 0.28), new Vector2(0.075, 0.47), new Vector2(0.039, 0.56), new Vector2(0, 0.59),
  ]
  const missileBodies = makeDraw(group, new InstancedMesh(new LatheGeometry(profile, 12),
    new MeshStandardMaterial({ color: '#b98352', emissive: '#6e2912', emissiveIntensity: 0.7, metalness: 0.47, roughness: 0.36 }),
    missileCapacity), 'VegaMissiles')
  const missileTrails = makeDraw(group, new InstancedMesh(beam,
    glow(new Color(1, 1, 1), 0.56), missileCapacity * trailSamples), 'VegaMissileTrails')
  const windup = makeDraw(group, new InstancedMesh(new SphereGeometry(1, 10, 7),
    glow(new Color(1, 1, 1), 0.49), 2), 'VegaWindup')
  // Allocate per-instance attributes before rendering any salvos.
  missileTrails.setColorAt(0, exhaustHot)
  windup.setColorAt(0, exhaustHot)
  return {
    totals, group, laserCores, laserHalos, missileBodies, missileTrails, windup,
    lasers: Array.from({ length: laserCapacity }, projectile),
    missiles: Array.from({ length: missileCapacity }, missile),
    pending: null as VegaContact | null,
    pendingKind: 'laser' as VegaAttack,
    pendingFor: 0,
    nextIn: 2.15,
    launchCount: 0,
    frameDamage: 0,
    damageKind: null as VegaAttack | null,
    damageDirection: new Vector3(),
    incoming: null as VegaAttack | null,
    threatTime: Infinity,
    threat: new Vector3(),
    aim: new Vector3(),
    source: new Vector3(),
    side: new Vector3(),
    closest: new Vector3(),
    relativeStart: new Vector3(),
    relativeStep: new Vector3(),
    previousShip: new Vector3(),
    transform: new Object3D(),
    turn: new Quaternion(),
    identity: new Quaternion(),
    faded: new Color(),
  }
}

export type VegaWeapons = ReturnType<typeof createVegaWeapons>

function chooseAttacker(fleet: VegaFleet, weapons: VegaWeapons, player: Vector3, heading: Vector3, preferred: VegaAttack) {
  let chosen: VegaContact | null = null
  let rank = Infinity
  // The opening attacks arrive in view. Later salvos can also come from the rear quarters.
  const desired = weapons.launchCount % 4 === 3 ? -0.68 : 0.82
  for (const contact of fleet.contacts) {
    if (!contact.object.visible) continue

    const difference = weapons.aim.copy(contact.object.position).sub(player)
    const distance = difference.length()
    const face = difference.dot(heading) / Math.max(distance, 0.01)
    const kind = contact.variant === 'classico' ? 'laser' : 'missile'
    const score = (kind === preferred ? 0 : 7) + Math.abs(face - desired) * 2.5
      + Math.abs(distance - 34) * 0.047 + (distance > 55 ? 3 : 0)
    if (score < rank) {
      chosen = contact
      rank = score
    }
  }
  return chosen
}

function spawnShot(shot: ReturnType<typeof projectile>, source: Vector3, direction: Vector3, speed: number, life: number) {
  shot.position.copy(source)
  shot.previous.copy(source)
  shot.direction.copy(direction)
  shot.orientation.setFromUnitVectors(up, direction)
  shot.distance = 0
  shot.speed = speed
  shot.age = 0
  shot.life = life
}

function fireFrom(weapons: VegaWeapons, attacker: VegaContact, player: Vector3, velocity: Vector3) {
  const object = attacker.object
  const base = weapons.source.copy(noseAxis).applyQuaternion(object.quaternion)
    .multiplyScalar(1.13).add(object.position)
  const side = weapons.side.copy(sideAxis).applyQuaternion(object.quaternion)
  const aim = weapons.aim
  if (weapons.pendingKind === 'laser') {
    const impactDelay = Math.min(0.82, base.distanceTo(player) / laserSpeed)
    let fired = false
    for (const wing of [-1, 1]) {
      const laser = weapons.lasers.find(item => item.life <= 0)
      if (!laser) continue

      const origin = weapons.closest.copy(base).addScaledVector(side, wing * 0.50)
      aim.copy(player).addScaledVector(velocity, impactDelay * 0.58)
        .addScaledVector(side, wing * 0.24).sub(origin).normalize()
      spawnShot(laser, origin, aim, laserSpeed, 2.15)
      fired = true
    }
    if (fired) weapons.totals.laserSalvos += 1
  } else {
    const rocket = weapons.missiles.find(item => item.life <= 0)
    if (!rocket) return

    aim.copy(player).addScaledVector(velocity, 0.28).sub(base).normalize()
    spawnShot(rocket, base, aim, missileSpeed, 4.1)
    rocket.trailIndex = 0
    rocket.trailCount = 1
    rocket.trailClock = 0
    rocket.trail[0].copy(base)
    weapons.totals.missileLaunches += 1
  }
  weapons.launchCount += 1
}

function trackAttack(weapons: VegaWeapons, fleet: VegaFleet, dt: number, player: Vector3, heading: Vector3, velocity: Vector3) {
  if (weapons.pending) {
    if (!weapons.pending.object.visible) {
      weapons.pending = null
      weapons.nextIn = 0.58
      return
    }
    weapons.pendingFor -= dt
    if (weapons.pendingFor <= 0) {
      fireFrom(weapons, weapons.pending, player, velocity)
      weapons.pending = null
      weapons.nextIn = Math.max(1.55, 2.12 - (fleet.wave - 1) * 0.095)
    }
    return
  }

  weapons.nextIn -= dt
  if (weapons.nextIn <= 0) {
    const prefer = weapons.launchCount % 2 === 0 ? 'laser' : 'missile'
    const attacker = chooseAttacker(fleet, weapons, player, heading, prefer)
    if (attacker) {
      weapons.pending = attacker
      weapons.pendingKind = attacker.variant === 'classico' ? 'laser' : 'missile'
      weapons.pendingFor = windupSeconds
      beginAttack(fleet, attacker, player, weapons.pendingKind)
    }
  }
}

function hitsShip(weapons: VegaWeapons, shot: ReturnType<typeof projectile>, currentShip: Vector3, radius: number) {
  // Sweep in ship-relative space so both the fast projectile and the moving ship count.
  const start = weapons.relativeStart.copy(shot.previous).sub(weapons.previousShip)
  const step = weapons.relativeStep.copy(shot.position).sub(currentShip).sub(start)
  const fraction = MathUtils.clamp(-start.dot(step) / Math.max(0.000001, step.lengthSq()), 0, 1)
  return start.addScaledVector(step, fraction).lengthSq() <= radius ** 2
}

function advanceProjectile(shot: ReturnType<typeof projectile>, dt: number) {
  shot.previous.copy(shot.position)
  shot.position.addScaledVector(shot.direction, shot.speed * dt)
  shot.distance += shot.speed * dt
  shot.life -= dt
  shot.age += dt
}

function updateMissile(weapons: VegaWeapons, rocket: ReturnType<typeof missile>, dt: number, player: Vector3, velocity: Vector3) {
  const direction = rocket.direction
  if (rocket.age < 2.75) {
    const aim = weapons.aim.copy(player).addScaledVector(velocity, 0.17).sub(rocket.position).normalize()
    // Limited turn and seeker life give the pilot a chance to shake the rocket.
    if (direction.dot(aim) > -0.30) {
      weapons.turn.setFromUnitVectors(direction, aim)
      weapons.turn.rotateTowards(weapons.identity, Math.max(0, weapons.turn.angleTo(weapons.identity) - dt * 0.80))
      direction.applyQuaternion(weapons.turn).normalize()
    }
  }
  rocket.speed = Math.min(25, rocket.speed + 3.8 * dt)
  rocket.orientation.setFromUnitVectors(up, direction)
  advanceProjectile(rocket, dt)
  rocket.trailClock += dt
  if (rocket.trailClock >= 0.058) {
    rocket.trailClock %= 0.058
    rocket.trailIndex = (rocket.trailIndex + 1) % trailSamples
    rocket.trailCount = Math.min(trailSamples, rocket.trailCount + 1)
    rocket.trail[rocket.trailIndex].copy(rocket.position)
  }
}

function registerThreat(weapons: VegaWeapons, kind: VegaAttack, position: Vector3, time: number) {
  if (time >= weapons.threatTime) return

  weapons.threatTime = time
  weapons.incoming = kind
  weapons.threat.copy(position)
}

function registerHit(weapons: VegaWeapons, kind: VegaAttack, direction: Vector3) {
  weapons.damageKind = kind
  weapons.damageDirection.copy(direction).negate()
  if (kind === 'laser') {
    weapons.frameDamage += 0.032
    weapons.totals.laserHits += 1
  } else {
    weapons.frameDamage += 0.136
    weapons.totals.missileHits += 1
  }
}

function renderWeapons(weapons: VegaWeapons) {
  const { transform, laserCores, laserHalos, missileBodies, missileTrails, windup } = weapons
  let laserCount = 0
  for (const laser of weapons.lasers) {
    if (laser.life <= 0) continue

    const length = Math.min(3.8, laser.distance)
    transform.position.copy(laser.position).addScaledVector(laser.direction, -length * 0.5)
    transform.quaternion.copy(laser.orientation)
    transform.scale.set(0.033, length, 0.033)
    transform.updateMatrix()
    laserCores.setMatrixAt(laserCount, transform.matrix)
    transform.scale.set(0.091, length, 0.091)
    transform.updateMatrix()
    laserHalos.setMatrixAt(laserCount, transform.matrix)
    laserCount += 1
  }
  let missileCount = 0
  let trailCount = 0
  for (const rocket of weapons.missiles) {
    if (rocket.life <= 0) continue

    transform.position.copy(rocket.position)
    transform.quaternion.copy(rocket.orientation)
    transform.scale.setScalar(1)
    transform.updateMatrix()
    missileBodies.setMatrixAt(missileCount, transform.matrix)
    missileCount += 1

    let newer = rocket.position
    for (let i = 0; i < rocket.trailCount; i += 1) {
      const older = rocket.trail[(rocket.trailIndex - i + trailSamples) % trailSamples]
      const segment = weapons.aim.copy(newer).sub(older)
      const length = segment.length()
      if (length > 0.028) {
        const heat = 1 - i / trailSamples
        const width = 0.035 + heat * 0.068
        transform.position.copy(older).lerp(newer, 0.5)
        transform.quaternion.setFromUnitVectors(up, segment.multiplyScalar(1 / length))
        transform.scale.set(width, length + 0.015, width)
        transform.updateMatrix()
        missileTrails.setMatrixAt(trailCount, transform.matrix)
        missileTrails.setColorAt(trailCount, weapons.faded.copy(exhaustHot).multiplyScalar(heat ** 1.7))
        trailCount += 1
      }
      newer = older
    }
  }

  let windupCount = 0
  if (weapons.pending) {
    const shooter = weapons.pending.object
    const laser = weapons.pendingKind === 'laser'
    const charge = 0.15 + 0.17 * (1 - weapons.pendingFor / windupSeconds)
    const tone = laser ? weapons.faded.setRGB(3.2, 0.16, 0.74) : exhaustHot
    for (const wing of laser ? [-1, 1] : [0]) {
      transform.position.set(wing * 0.50, 0, 1.17).applyQuaternion(shooter.quaternion).add(shooter.position)
      transform.quaternion.identity()
      transform.scale.setScalar(charge)
      transform.updateMatrix()
      windup.setMatrixAt(windupCount, transform.matrix)
      windup.setColorAt(windupCount, tone)
      windupCount += 1
    }
  }

  laserCores.count = laserHalos.count = laserCount
  missileBodies.count = missileCount
  missileTrails.count = trailCount
  windup.count = windupCount
  for (const mesh of [laserCores, laserHalos, missileBodies, missileTrails, windup]) {
    mesh.instanceMatrix.needsUpdate = true
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
  }
}

export function clearVegaWeapons(weapons: VegaWeapons, player: Vector3) {
  weapons.previousShip.copy(player)
  weapons.pending = null
  weapons.incoming = null
  weapons.nextIn = 2.15
  weapons.frameDamage = 0
  weapons.damageKind = null
  for (const shot of weapons.lasers) shot.life = 0
  for (const shot of weapons.missiles) shot.life = 0
  for (const mesh of [weapons.laserCores, weapons.laserHalos, weapons.missileBodies, weapons.missileTrails, weapons.windup]) {
    mesh.count = 0
  }
}

export function updateVegaWeapons(weapons: VegaWeapons, fleet: VegaFleet, dt: number, player: Vector3, heading: Vector3, velocity: Vector3) {
  if (fleet.stage !== 'combat') {
    clearVegaWeapons(weapons, player)
    return
  }

  weapons.frameDamage = 0
  weapons.damageKind = null
  weapons.incoming = null
  weapons.threatTime = Infinity
  trackAttack(weapons, fleet, dt, player, heading, velocity)

  for (const laser of weapons.lasers) {
    if (laser.life <= 0) continue
    advanceProjectile(laser, dt)
    if (hitsShip(weapons, laser, player, shipRadius)) {
      laser.life = 0
      registerHit(weapons, 'laser', laser.direction)
    } else {
      const toward = weapons.aim.copy(player).sub(laser.position)
      const approach = toward.dot(laser.direction) / Math.max(0.001, toward.length())
      if (approach > 0.64) registerThreat(weapons, 'laser', laser.position, toward.length() / laserSpeed + (1 - approach))
    }
  }
  for (const rocket of weapons.missiles) {
    if (rocket.life <= 0) continue
    updateMissile(weapons, rocket, dt, player, velocity)
    if (hitsShip(weapons, rocket, player, shipRadius + 0.23)) {
      rocket.life = 0
      registerHit(weapons, 'missile', rocket.direction)
    } else {
      const toward = weapons.aim.copy(player).sub(rocket.position)
      const approach = toward.dot(rocket.direction) / Math.max(0.001, toward.length())
      if (approach > 0.12) registerThreat(weapons, 'missile', rocket.position, toward.length() / rocket.speed)
    }
  }

  if (weapons.pending) {
    registerThreat(weapons, weapons.pendingKind, weapons.pending.object.position, 0.95 + weapons.pendingFor)
  }
  weapons.previousShip.copy(player)
  renderWeapons(weapons)
}

export function disposeVegaWeapons(weapons: VegaWeapons) {
  const geometries = new Set<BufferGeometry>()
  for (const mesh of [weapons.laserCores, weapons.laserHalos, weapons.missileBodies, weapons.missileTrails, weapons.windup]) {
    mesh.dispose()
    const material = mesh.material as MeshBasicMaterial | MeshStandardMaterial
    material.dispose()
    geometries.add(mesh.geometry)
  }
  for (const geometry of geometries) geometry.dispose()
}
