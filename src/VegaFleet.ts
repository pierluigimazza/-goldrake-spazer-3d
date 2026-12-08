import {
  AdditiveBlending, CylinderGeometry, DynamicDrawUsage, Group, InstancedMesh,
  MathUtils, Matrix4, Mesh, Object3D, Quaternion, Raycaster, ShaderMaterial, Vector3, type Intersection,
} from 'three'

export type VegaStage = 'approach' | 'launch' | 'formation' | 'combat' | 'regroup'
export type VegaVariant = 'classico' | 'serpente'
export type VegaAttack = 'laser' | 'missile'

export const initialWaveSize = 12
export const hullCapacity = 3

const waveSizes = [initialWaveSize, 15, 10, 14, 13, 11]
const capacity = Math.max(...waveSizes)
const arrivalSeconds = 1.1
const launchInterval = 0.25
const launchSeconds = 1.82
const formationSeconds = 2.45
const regroupSeconds = 3.0
const forward = new Vector3(0, 0, 1)
const up = new Vector3(0, 1, 0)
const carrierPosition = new Vector3(8.4, 14.1, -46.5)

const assetBase = import.meta.env.BASE_URL + 'models/'
export const fleetUrls = [
  assetBase + 'vega.glb?v=3',
  assetBase + 'vega-serpente.glb',
  assetBase + 'vega-carrier.glb',
]

function prepareModel(source: Group, group: Group) {
  const parts: { draws: InstancedMesh; collider: Mesh; local: Matrix4 }[] = []
  let radius = 0
  source.updateMatrixWorld(true)
  source.traverse(object => {
    if (!(object instanceof Mesh)) return

    const draws = new InstancedMesh(object.geometry, object.material, capacity)
    draws.instanceMatrix.setUsage(DynamicDrawUsage)
    draws.count = 0
    // The slot count changes as craft emerge and break away from the carrier.
    draws.frustumCulled = false
    group.add(draws)

    const collider = new Mesh(object.geometry, object.material)
    const local = object.matrixWorld.clone()
    object.geometry.computeBoundingSphere()
    const sphere = object.geometry.boundingSphere
    if (sphere) {
      radius = Math.max(radius,
        sphere.center.clone().applyMatrix4(local).length() + sphere.radius * local.getMaxScaleOnAxis())
    }
    parts.push({ draws, collider, local })
  })

  return { parts, radius, count: 0 }
}

function launchPlume() {
  const material = new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: AdditiveBlending,
    toneMapped: false,
    vertexShader: `
      varying float vAlong;
      void main() {
        vAlong = uv.y;
        gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying float vAlong;
      void main() {
        float head = smoothstep(0.07, 0.99, vAlong);
        gl_FragColor = vec4(mix(vec3(0.18, 0.42, 0.97), vec3(0.45, 0.99, 1.76), head), head * head * 0.31);
        #include <colorspace_fragment>
      }
    `,
  })
  const mesh = new InstancedMesh(new CylinderGeometry(0.16, 0.025, 1, 7, 1, true), material, capacity)
  mesh.name = 'Scie di lancio Vega'
  mesh.instanceMatrix.setUsage(DynamicDrawUsage)
  mesh.count = 0
  mesh.frustumCulled = false
  return mesh
}

function createContact(index: number) {
  const object = new Group()
  object.name = `VegaContact${String(index + 1).padStart(2, '0')}`
  object.visible = false
  return {
    object, index, variant: 'classico' as VegaVariant, hull: hullCapacity,
    slot: new Vector3(), column: 0, row: 0,
    direction: forward.clone(), velocity: new Vector3(), bank: 0, runAt: -Infinity,
    runOrigin: new Vector3(), runDirection: new Vector3(),
  }
}

export type VegaContact = ReturnType<typeof createContact>

export function createFleet(classic: Group, serpent: Group, carrierModel: Group) {
  const group = new Group()
  group.name = 'VegaFleet'

  const carrier = new Group()
  carrier.name = 'VegaCarrier'
  carrier.add(carrierModel.clone(true))
  carrier.position.copy(carrierPosition)
  carrier.rotation.set(0.41, -0.21, 0.10, 'YXZ')
  group.add(carrier)

  const leftBay = carrier.getObjectByName('Bay_L')
  const rightBay = carrier.getObjectByName('Bay_R')
  if (!leftBay || !rightBay) throw new Error('Boccaporti di lancio Vega mancanti')

  const models = {
    classico: prepareModel(classic, group),
    serpente: prepareModel(serpent, group),
  }
  const plumes = launchPlume()
  group.add(plumes)
  const contacts = Array.from({ length: capacity }, (_, index) => {
    const contact = createContact(index)
    group.add(contact.object)
    return contact
  })

  const fleet = {
    group, carrier, models, plumes, contacts,
    bays: [leftBay, rightBay],
    bayPoints: [new Vector3(), new Vector3()],
    stage: 'approach' as VegaStage,
    wave: 0,
    waveSize: initialWaveSize,
    launched: 0,
    remaining: initialWaveSize,
    elapsed: 0,
    worldTime: 0,
    center: new Vector3(),
    destination: new Vector3(),
    heading: new Vector3(),
    path: new Vector3(),
    exit: new Vector3(),
    settle: new Vector3(),
    flightRight: new Vector3(),
    flightUp: new Vector3(),
    turn: new Vector3(),
    attitude: new Quaternion(),
    roll: new Quaternion(),
    trail: new Object3D(),
    matrix: new Matrix4(),
    intersections: [] as Intersection[],
    raycaster: new Raycaster(),
  }
  beginWave(fleet)
  return fleet
}

export type VegaFleet = ReturnType<typeof createFleet>

function beginWave(fleet: VegaFleet) {
  fleet.wave += 1
  fleet.waveSize = waveSizes[(fleet.wave - 1) % waveSizes.length]
  fleet.remaining = fleet.waveSize
  fleet.launched = 0
  fleet.elapsed = 0
  fleet.stage = fleet.wave === 1 ? 'approach' : 'launch'

  // Deeper rows spread into a wedge apparent from the pilot's position.
  const rows = fleet.waveSize <= 12
    ? [fleet.waveSize - 9, 4, 5]
    : [3, 5, fleet.waveSize - 8]
  let index = 0
  for (const [row, size] of rows.entries()) {
    for (let column = 0; column < size; column += 1, index += 1) {
      const contact = fleet.contacts[index]
      const lateral = column - (size - 1) * 0.5
      const mixed = (index + (fleet.wave - 1) * 2) % 4
      contact.variant = mixed === 0 || mixed === 3 ? 'classico' : 'serpente'
      contact.hull = hullCapacity
      contact.direction.copy(forward)
      contact.velocity.set(0, 0, 0)
      contact.bank = 0
      contact.runAt = -Infinity
      contact.column = lateral
      contact.row = row
      contact.slot.set(4.2 + lateral * 4.15, 0.55 + row * 2.15 + Math.abs(lateral) * 0.16,
        -25.8 - row * 3.15 - Math.abs(lateral) * 0.55)
      contact.object.userData.variant = contact.variant
    }
  }
  for (const contact of fleet.contacts) {
    contact.object.visible = false
    contact.object.userData.hull = contact.index < fleet.waveSize ? contact.hull : 0
    contact.object.userData.attack = null
  }
}

function advanceStage(fleet: VegaFleet, delta: number) {
  fleet.elapsed += delta
  if (fleet.stage === 'approach' && fleet.elapsed >= arrivalSeconds) {
    fleet.stage = 'launch'
    fleet.elapsed -= arrivalSeconds
  } else if (fleet.stage === 'launch') {
    const lastArrival = (fleet.waveSize - 1) * launchInterval + launchSeconds
    if (fleet.elapsed >= lastArrival) {
      fleet.stage = 'formation'
      fleet.elapsed -= lastArrival
    }
  } else if (fleet.stage === 'formation' && fleet.elapsed >= formationSeconds) {
    fleet.stage = 'combat'
    fleet.elapsed -= formationSeconds
  } else if (fleet.stage === 'regroup' && fleet.elapsed >= regroupSeconds) {
    beginWave(fleet)
  }
}

function holdSlot(contact: VegaContact, time: number) {
  contact.object.position.copy(contact.slot)
  contact.object.position.y += Math.sin(time * 1.25 + contact.row * 0.23) * 0.12
  contact.object.rotation.set(0.32, contact.column * -0.037,
    contact.column * -0.041 + Math.sin(time * 1.8) * 0.047, 'YXZ')
  contact.object.scale.setScalar(0.83)
}

function leaveBay(fleet: VegaFleet, contact: VegaContact, t: number) {
  const bay = fleet.bayPoints[contact.index % 2]
  // Early tangent leaves the mouth along its forward axis before the ship fans out.
  const exit = fleet.exit.copy(bay).addScaledVector(fleet.heading, 5.2)
  const settle = fleet.settle.copy(contact.slot).addScaledVector(forward, -3.2)
  const remaining = 1 - t
  const position = contact.object.position.copy(bay).multiplyScalar(remaining ** 3)
    .addScaledVector(exit, 3 * remaining ** 2 * t)
    .addScaledVector(settle, 3 * remaining * t ** 2)
    .addScaledVector(contact.slot, t ** 3)
  const direction = fleet.path.copy(exit).sub(bay).multiplyScalar(remaining ** 2)
    .addScaledVector(settle, 2 * remaining * t).addScaledVector(exit, -2 * remaining * t)
    .addScaledVector(contact.slot, t ** 2).addScaledVector(settle, -(t ** 2))
  const settleAmount = MathUtils.smoothstep(t, 0.69, 1)
  contact.object.rotation.set(
    MathUtils.lerp(Math.atan2(-direction.y, Math.hypot(direction.x, direction.z)) + 0.12, 0.32, settleAmount),
    MathUtils.lerp(Math.atan2(direction.x, direction.z), contact.column * -0.037, settleAmount),
    contact.column * (0.046 * Math.sin(t * Math.PI) - 0.041 * settleAmount), 'YXZ',
  )
  position.y += Math.sin(t * Math.PI) * 0.24
  contact.object.scale.setScalar(MathUtils.lerp(0.42, 0.83, MathUtils.smoothstep(t, 0.10, 0.85)))
}

export function beginAttack(fleet: VegaFleet, contact: VegaContact, player: Vector3, kind: VegaAttack) {
  contact.runAt = fleet.elapsed
  contact.runOrigin.copy(contact.object.position)
  contact.runDirection.copy(player).sub(contact.runOrigin).normalize()
  contact.object.userData.attack = kind
}

function fight(fleet: VegaFleet, contact: VegaContact, time: number, dt: number, player: Vector3, blend: number) {
  const serpent = contact.variant === 'serpente'
  const phase = contact.index * Math.PI * 2 / fleet.waveSize
  const orbit = phase + time * (serpent ? 0.40 : 0.32)
  const tier = contact.index % 5
  const latitude = Math.sin(orbit + phase * 0.67) * 0.57 + Math.sin(time * 0.54 + phase * 2.08) * 0.22
  const radius = 30 + tier * 3.5 + Math.sin(orbit * 1.65 + phase * 0.44) * 3.4
  const horizontal = radius * Math.cos(latitude)
  const destination = fleet.destination.set(
    fleet.center.x + Math.sin(orbit) * horizontal,
    fleet.center.y + Math.sin(latitude) * radius,
    fleet.center.z - Math.cos(orbit) * horizontal,
  )
  destination.lerpVectors(contact.slot, destination, blend)

  const runTime = time - contact.runAt
  const attack = MathUtils.smoothstep(runTime, 0, 0.55) * (1 - MathUtils.smoothstep(runTime, 1.05, 2.35))
  if (attack > 0) {
    fleet.exit.copy(contact.runOrigin).addScaledVector(contact.runDirection, 7.7 * runTime)
    destination.lerp(fleet.exit, attack)
  } else if (contact.object.userData.attack && runTime >= 2.35) {
    contact.object.userData.attack = null
  }

  // Keep the fight around the moving pilot after the break from the carrier.
  if (blend === 1) {
    const relative = fleet.settle.copy(destination).sub(player)
    if (relative.lengthSq() > 59 ** 2) destination.copy(player).add(relative.setLength(59))
    else if (relative.lengthSq() < 18 ** 2 && relative.lengthSq() > 0.000001) {
      destination.copy(player).add(relative.setLength(18))
    }
  }

  const movement = fleet.path.copy(destination).sub(contact.object.position)
  contact.velocity.copy(movement).multiplyScalar(1 / Math.max(dt, 0.001)).clampLength(0, 30)
  contact.object.position.copy(destination)
  if (movement.lengthSq() > 0.0000001) {
    movement.normalize()
    const turn = fleet.turn.crossVectors(contact.direction, movement).dot(up)
    const bank = MathUtils.clamp(-turn / Math.max(dt, 0.01) * 0.70, -0.75, 0.75)
    contact.bank = MathUtils.damp(contact.bank, bank, 4.7, dt)
    contact.direction.copy(movement)

    // Bank into the measured turn, with staggered full rolls during the looping passes.
    const rollTime = (time + contact.index * 1.31) % (serpent ? 9.4 : 12.2)
    const acrobatics = MathUtils.smoothstep(rollTime, 4.3, 5.65) * Math.PI * 2
    const nose = fleet.heading.copy(movement)
    if (attack > 0) {
      fleet.exit.copy(player).sub(destination).normalize()
      nose.lerp(fleet.exit, attack * 0.89).normalize()
    }
    const right = fleet.flightRight.crossVectors(up, nose)
    if (right.lengthSq() < 0.000001) right.set(1, 0, 0).addScaledVector(nose, -nose.x)
    right.normalize()
    const crown = fleet.flightUp.crossVectors(nose, right)
    fleet.attitude.setFromRotationMatrix(fleet.matrix.makeBasis(right, crown, nose))
    fleet.roll.setFromAxisAngle(forward, contact.bank + acrobatics)
    contact.object.quaternion.slerp(fleet.attitude.multiply(fleet.roll), 1 - Math.exp(-dt * 10))
  }
  contact.object.scale.setScalar(MathUtils.lerp(0.83, serpent ? 0.91 : 0.96, blend))
}

export function updateFleet(fleet: VegaFleet, delta: number, dt: number, camera: Vector3) {
  const choreographyDelta = Math.min(delta, 0.35)
  advanceStage(fleet, fleet.stage === 'combat' ? dt : choreographyDelta)
  fleet.worldTime += choreographyDelta
  fleet.carrier.rotation.y = -0.21 + Math.sin(fleet.worldTime * 0.19) * 0.055
  fleet.carrier.rotation.z = 0.10 + Math.sin(fleet.worldTime * 0.21) * 0.035
  fleet.carrier.updateMatrixWorld(true)
  for (const [index, bay] of fleet.bays.entries()) bay.getWorldPosition(fleet.bayPoints[index])
  fleet.heading.copy(forward).applyQuaternion(fleet.carrier.quaternion)

  const { stage, elapsed } = fleet
  if (stage === 'launch') fleet.launched = Math.min(fleet.waveSize, 1 + Math.floor(elapsed / launchInterval))
  if (stage === 'combat') {
    fleet.center.lerp(camera, 1 - Math.exp(-dt * 4.2))
    const lag = fleet.path.copy(fleet.center).sub(camera)
    if (lag.lengthSq() > 6.3 ** 2) fleet.center.copy(camera).add(lag.setLength(6.3))
  }
  const breach = MathUtils.smoothstep(elapsed, 0, 2.2)
  let plumeCount = 0
  for (const model of Object.values(fleet.models)) model.count = 0
  for (const contact of fleet.contacts) {
    const object = contact.object
    object.visible = contact.index < fleet.launched && contact.hull > 0
    if (!object.visible) continue

    const launchProgress = Math.min(1, (elapsed - contact.index * launchInterval) / launchSeconds)
    const departing = stage === 'launch' && launchProgress < 1
    if (departing) leaveBay(fleet, contact, launchProgress)
    else if (stage === 'combat') fight(fleet, contact, elapsed, dt, camera, breach)
    else holdSlot(contact, fleet.worldTime)

    object.updateMatrixWorld(true)
    const model = fleet.models[contact.variant]
    for (const { draws, local } of model.parts) {
      draws.setMatrixAt(model.count, fleet.matrix.multiplyMatrices(object.matrix, local))
    }
    model.count += 1

    const trail = fleet.trail
    const length = departing ? 2.1 * Math.sin(launchProgress * Math.PI) + 0.33 : 0.73
    const direction = fleet.path.copy(forward).applyQuaternion(object.quaternion)
    trail.position.copy(object.position).addScaledVector(direction, -1.02 - length * 0.49)
    trail.quaternion.setFromUnitVectors(up, direction)
    trail.scale.set(0.82, length, 0.82)
    trail.updateMatrix()
    fleet.plumes.setMatrixAt(plumeCount, trail.matrix)
    plumeCount += 1
  }
  for (const model of Object.values(fleet.models)) {
    for (const { draws } of model.parts) {
      draws.count = model.count
      draws.instanceMatrix.needsUpdate = true
    }
  }
  fleet.plumes.count = plumeCount
  fleet.plumes.instanceMatrix.needsUpdate = true
}

export function hitContact(fleet: VegaFleet, contact: VegaContact, damage = 1) {
  if (contact.hull <= 0) return false
  contact.hull = Math.max(0, contact.hull - damage)
  contact.object.userData.hull = contact.hull
  if (contact.hull > 0) return false

  contact.object.visible = false
  contact.object.userData.attack = null
  fleet.remaining -= 1
  if (fleet.remaining === 0) {
    fleet.stage = 'regroup'
    fleet.elapsed = 0
  }
  return true
}

function hitVegaModel(fleet: VegaFleet, contact: VegaContact, transform: Matrix4, limit: number) {
  const { raycaster, intersections } = fleet
  let nearest = Infinity
  for (const { collider, local } of fleet.models[contact.variant].parts) {
    collider.matrixWorld.multiplyMatrices(transform, local)
    collider.raycast(raycaster, intersections)
    for (const intersection of intersections) {
      if (intersection.distance <= limit) nearest = Math.min(nearest, intersection.distance)
    }
    intersections.length = 0
  }
  return nearest
}

export function traceVegaContact(fleet: VegaFleet, contact: VegaContact, transform: Matrix4,
  origin: Vector3, direction: Vector3, limit: number) {
  fleet.raycaster.ray.set(origin, direction)
  fleet.raycaster.far = limit
  return hitVegaModel(fleet, contact, transform, limit)
}

export function traceFleet(start: Vector3, end: Vector3, fleet: VegaFleet,
  result: { contact: VegaContact | null; fraction: number }, ignored: VegaContact | null = null) {
  result.contact = null
  const { raycaster } = fleet
  const direction = raycaster.ray.direction.subVectors(end, start)
  const length = direction.length()
  if (fleet.stage !== 'combat' || length < 0.00001) return

  raycaster.ray.origin.copy(start)
  direction.multiplyScalar(1 / length)
  raycaster.far = length
  let closest = length
  for (const contact of fleet.contacts) {
    const object = contact.object
    if (!object.visible || contact === ignored) continue

    const model = fleet.models[contact.variant]
    const radius = model.radius * object.scale.x
    const ahead = fleet.path.copy(object.position).sub(start).dot(direction)
    if (ahead < -radius || ahead > closest + radius
      || raycaster.ray.distanceSqToPoint(object.position) > radius ** 2) continue

    const distance = hitVegaModel(fleet, contact, object.matrixWorld, closest)
    if (distance > closest) continue

    closest = distance
    result.contact = contact
  }
  result.fraction = closest / length
}

export function disposeFleet(fleet: VegaFleet) {
  for (const model of Object.values(fleet.models)) {
    for (const { draws } of model.parts) draws.dispose()
  }
  fleet.plumes.dispose()
  fleet.plumes.geometry.dispose()
  fleet.plumes.material.dispose()
}
