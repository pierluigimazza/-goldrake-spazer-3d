import { MathUtils, Matrix4, Quaternion, Vector3 } from 'three'
import { traceFleet, traceVegaContact, type VegaContact, type VegaFleet } from './VegaFleet'

const scanRange = 128
const sampleSeconds = 0.0005
const maxFlightStep = 0.15
const forward = new Vector3(0, 0, -1)

function pose() {
  return { position: new Vector3(), rotation: new Quaternion() }
}

export function createSightSweep(fleet: VegaFleet) {
  return {
    ready: false,
    previous: pose(),
    current: pose(),
    contacts: fleet.contacts.map(() => ({ ...pose(), scale: new Vector3(), visible: false })),
    relativeStart: new Vector3(),
    relativeEnd: new Vector3(),
    relativeCenter: new Vector3(),
    origin: new Vector3(),
    direction: new Vector3(),
    rotation: new Quaternion(),
    contactPose: pose(),
    scale: new Vector3(),
    transform: new Matrix4(),
    directHit: { contact: null as VegaContact | null, fraction: 0 },
    hitDistance: Infinity,
  }
}

type SightSweep = ReturnType<typeof createSightSweep>

export function rememberSightFrame(sweep: SightSweep, fleet: VegaFleet, position: Vector3, rotation: Quaternion) {
  sweep.previous.position.copy(position)
  sweep.previous.rotation.copy(rotation)
  for (const { index, object } of fleet.contacts) {
    const saved = sweep.contacts[index]
    saved.visible = object.visible
    if (!saved.visible) continue

    saved.position.copy(object.position)
    saved.rotation.copy(object.quaternion)
    saved.scale.copy(object.scale)
  }
  sweep.ready = true
}

function findCrossing(sweep: SightSweep, fleet: VegaFleet, contact: VegaContact,
  radius: number, motionBound: number, start: number, end: number, levels: number): number {
  const halfway = (start + end) / 2
  const direction = sweep.direction.copy(forward)
    .applyQuaternion(sweep.rotation.slerpQuaternions(sweep.previous.rotation, sweep.current.rotation, halfway))
  const center = sweep.relativeCenter.lerpVectors(sweep.relativeStart, sweep.relativeEnd, halfway)
  const depth = MathUtils.clamp(center.dot(direction), 0, scanRange)
  const reach = radius + motionBound * (end - halfway)
  // The maximum relative translation and angular travel bound the whole interval.
  if (center.addScaledVector(direction, -depth).lengthSq() > reach * reach) return Infinity

  if (levels > 0) {
    const early = findCrossing(sweep, fleet, contact, radius, motionBound, start, halfway, levels - 1)
    if (Number.isFinite(early)) return early
    return findCrossing(sweep, fleet, contact, radius, motionBound, halfway, end, levels - 1)
  }

  const { object } = contact
  const saved = sweep.contacts[contact.index]
  const origin = sweep.origin.lerpVectors(sweep.previous.position, sweep.current.position, halfway)
  sweep.contactPose.position.lerpVectors(saved.position, object.position, halfway)
  sweep.contactPose.rotation.slerpQuaternions(saved.rotation, object.quaternion, halfway)
  sweep.scale.lerpVectors(saved.scale, object.scale, halfway)
  sweep.transform.compose(sweep.contactPose.position, sweep.contactPose.rotation, sweep.scale)
  sweep.hitDistance = traceVegaContact(fleet, contact, sweep.transform, origin, direction, scanRange)
  return Number.isFinite(sweep.hitDistance) ? halfway : Infinity
}

export function findSightTarget(sweep: SightSweep, fleet: VegaFleet, position: Vector3, rotation: Quaternion,
  elapsed: number, ignored: VegaContact | null = null) {
  if (fleet.stage !== 'combat') return null

  if (sweep.ready && elapsed > 0) {
    sweep.current.position.copy(position)
    sweep.current.rotation.copy(rotation)
    const turn = sweep.previous.rotation.angleTo(rotation)
    const levels = Math.max(0, Math.ceil(Math.log2(Math.min(elapsed, maxFlightStep) / sampleSeconds)))
    let first = Infinity
    let nearest = Infinity
    let target: VegaContact | null = null

    for (const contact of fleet.contacts) {
      const { object } = contact
      const saved = sweep.contacts[contact.index]
      if (contact === ignored || !saved.visible || !object.visible) continue

      const from = sweep.relativeStart.copy(saved.position).sub(sweep.previous.position)
      const to = sweep.relativeEnd.copy(object.position).sub(position)
      const radius = fleet.models[contact.variant].radius * Math.max(
        saved.scale.x, saved.scale.y, saved.scale.z, object.scale.x, object.scale.y, object.scale.z,
      )
      const farthest = Math.min(scanRange, Math.max(from.length(), to.length()))
      const motionBound = from.distanceTo(to) + turn * farthest
      if (motionBound < 1e-8 && saved.rotation.equals(object.quaternion) && saved.scale.equals(object.scale)) continue

      const crossed = findCrossing(sweep, fleet, contact, radius, motionBound, 0, 1, levels)
      if (!Number.isFinite(crossed)) continue

      if (crossed < first || (crossed === first && sweep.hitDistance < nearest)) {
        first = crossed
        nearest = sweep.hitDistance
        target = contact
      }
    }
    if (target) return target
  }

  const end = sweep.origin.copy(forward).applyQuaternion(rotation).multiplyScalar(scanRange).add(position)
  traceFleet(position, end, fleet, sweep.directHit, ignored)
  return sweep.directHit.contact
}
