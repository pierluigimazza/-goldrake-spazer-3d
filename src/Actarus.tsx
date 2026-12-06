import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { Euler, MathUtils, Mesh, Object3D, Quaternion, Vector3 } from 'three'
import { axis, pitchLimit, yawLimit } from './flight'
import type { FlightInputRef } from './flight'

const pilotUrl = `${import.meta.env.BASE_URL}models/actarus.glb?v=8`
const leverLimit = MathUtils.degToRad(12)
const jointTolerance = 0.00001
type Side = 'L' | 'R'

interface PilotPose {
  spinePitch: number
  spineYaw: number
  spineRoll: number
  spineRise: number
  leftPitch: number
  leftRoll: number
  rightPitch: number
  rightRoll: number
  helmetPitch: number
  helmetYaw: number
  helmetRoll: number
}

function pilotJoint(model: Object3D, name: string) {
  const joint = model.getObjectByName(name)
  if (!joint) throw new Error(`Giunto di Actarus mancante: ${name}`)
  return joint
}

function bindArm(model: Object3D, side: Side) {
  const shoulder = pilotJoint(model, `Shoulder_${side}`)
  const elbow = pilotJoint(model, `Elbow_${side}`)
  const hand = pilotJoint(model, `Hand_${side}`)
  const lever = pilotJoint(model, `Lever_${side}`)
  const shoulderParent = shoulder.parent
  if (!shoulderParent || elbow.parent !== shoulder || hand.parent !== elbow) {
    throw new Error(`Gerarchia del braccio di Actarus non valida: ${side}`)
  }

  const upperLength = elbow.position.length()
  const foreLength = hand.position.length()
  const neutralUpper = elbow.position.clone().normalize()
  const neutralFore = hand.position.clone().normalize()
  const neutralReach = hand.position.clone().applyQuaternion(elbow.quaternion)
    .add(elbow.position).normalize()
  const neutralBend = elbow.position.clone()
    .addScaledVector(neutralReach, -elbow.position.dot(neutralReach)).normalize()
  const handInLever = lever.worldToLocal(hand.getWorldPosition(new Vector3()))
  const handRotationInLever = lever.getWorldQuaternion(new Quaternion()).invert()
    .multiply(hand.getWorldQuaternion(new Quaternion()))

  return {
    shoulder, shoulderParent, elbow, hand, lever, upperLength, foreLength,
    neutralUpper, neutralFore, neutralReach, neutralBend, handInLever, handRotationInLever,
    shoulderBase: shoulder.quaternion.clone(),
    inverseShoulderBase: shoulder.quaternion.clone().invert(),
    elbowBase: elbow.quaternion.clone(),
    inverseElbowBase: elbow.quaternion.clone().invert(),
    leverBase: lever.quaternion.clone(),
    reach: new Vector3(),
    bend: new Vector3(),
    solvedElbow: new Vector3(),
    solvedFore: new Vector3(),
    euler: new Euler(0, 0, 0, 'ZXY'),
    rotation: new Quaternion(),
    upperSwing: new Quaternion(),
    gripRotation: new Quaternion(),
  }
}

type Arm = ReturnType<typeof bindArm>

export function bindPilotRig(model: Object3D) {
  model.updateMatrixWorld(true)
  const spine = pilotJoint(model, 'Spine')
  const helmet = pilotJoint(model, 'Helmet')

  return {
    left: bindArm(model, 'L'),
    right: bindArm(model, 'R'),
    spine,
    spineBase: spine.quaternion.clone(),
    spineSeatHeight: spine.position.y,
    spineEuler: new Euler(0, 0, 0, 'YXZ'),
    spineRotation: new Quaternion(),
    helmet,
    helmetBase: helmet.quaternion.clone(),
    helmetEuler: new Euler(0, 0, 0, 'YXZ'),
    helmetRotation: new Quaternion(),
  }
}

function poseArm(arm: Arm, pitch: number, roll: number) {
  const tilt = Math.max(1, Math.hypot(pitch, roll) / leverLimit)
  arm.rotation.setFromEuler(arm.euler.set(pitch / tilt, 0, roll / tilt))
  arm.lever.quaternion.copy(arm.leverBase).multiply(arm.rotation)

  // Solve the two rigid limb lengths in the shoulder's bind space.
  arm.reach.copy(arm.handInLever)
  arm.lever.localToWorld(arm.reach)
  arm.shoulderParent.worldToLocal(arm.reach)
  arm.reach.sub(arm.shoulder.position).applyQuaternion(arm.inverseShoulderBase)
  const distance = MathUtils.clamp(
    arm.reach.length(),
    Math.abs(arm.upperLength - arm.foreLength) + jointTolerance,
    arm.upperLength + arm.foreLength - jointTolerance,
  )
  arm.reach.normalize()

  const along = (arm.upperLength ** 2 - arm.foreLength ** 2 + distance ** 2) / (2 * distance)
  const out = Math.sqrt(Math.max(0, arm.upperLength ** 2 - along ** 2))
  arm.rotation.setFromUnitVectors(arm.neutralReach, arm.reach)
  arm.bend.copy(arm.neutralBend).applyQuaternion(arm.rotation)
  arm.solvedElbow.copy(arm.reach).multiplyScalar(along).addScaledVector(arm.bend, out)
  arm.solvedFore.copy(arm.reach).multiplyScalar(distance).sub(arm.solvedElbow).normalize()

  arm.upperSwing.setFromUnitVectors(arm.neutralUpper, arm.solvedElbow.normalize())
  arm.shoulder.quaternion.copy(arm.shoulderBase).multiply(arm.upperSwing)
  arm.solvedFore.applyQuaternion(arm.upperSwing.invert()).applyQuaternion(arm.inverseElbowBase)
  arm.rotation.setFromUnitVectors(arm.neutralFore, arm.solvedFore)
  arm.elbow.quaternion.copy(arm.elbowBase).multiply(arm.rotation)

  // Match the glove to the lever in both position and orientation.
  arm.lever.getWorldQuaternion(arm.gripRotation).multiply(arm.handRotationInLever)
  arm.elbow.getWorldQuaternion(arm.rotation).invert()
  arm.hand.quaternion.copy(arm.rotation).multiply(arm.gripRotation)
}

export function posePilotRig(rig: ReturnType<typeof bindPilotRig>, pose: PilotPose) {
  rig.spineRotation.setFromEuler(rig.spineEuler.set(pose.spinePitch, pose.spineYaw, pose.spineRoll))
  rig.spine.quaternion.copy(rig.spineBase).multiply(rig.spineRotation)
  rig.spine.position.y = rig.spineSeatHeight + pose.spineRise

  // The arms solve against the fixed controls after the seat pivot moves.
  poseArm(rig.left, pose.leftPitch, pose.leftRoll)
  poseArm(rig.right, pose.rightPitch, pose.rightRoll)
  rig.helmetRotation.setFromEuler(rig.helmetEuler.set(pose.helmetPitch, pose.helmetYaw, pose.helmetRoll))
  rig.helmet.quaternion.copy(rig.helmetBase).multiply(rig.helmetRotation)
}

export function Actarus({ input }: { input: FlightInputRef }) {
  const { scene } = useGLTF(pilotUrl)
  const { model, rig } = useMemo(() => {
    const model = scene.clone(true)
    model.traverse((object) => {
      if (!(object instanceof Mesh)) return
      object.castShadow = true
      object.receiveShadow = true
    })
    return { model, rig: bindPilotRig(model) }
  }, [scene])
  const motion = useRef({
    time: 0,
    settledSteer: 0,
    steadyPitch: 0,
    shotSequence: input.current.shotSequence,
    shotImpulse: 0,
    shotBrace: 0,
    pose: {
      spinePitch: 0, spineYaw: 0, spineRoll: 0, spineRise: 0,
      leftPitch: 0, leftRoll: 0, rightPitch: 0, rightRoll: 0,
      helmetPitch: 0, helmetYaw: 0, helmetRoll: 0,
    },
  })

  useFrame((_, delta) => {
    const controls = input.current
    if (controls.started && !controls.active) return
    const dt = Math.min(delta, 0.05)
    const state = motion.current
    const pose = state.pose
    state.time += dt

    const slide = axis(controls.keys, 'KeyD', 'KeyA')
    const thrust = controls.thrust
    const heading = -controls.yaw / yawLimit
    const steer = MathUtils.clamp(heading * 0.92 + slide * 0.63 + controls.roll * 0.50, -1, 1)
    const climb = MathUtils.clamp(controls.pitch / pitchLimit * 0.81 + thrust * 0.68, -1, 1)
    const breath = Math.sin(state.time * 1.65)
    const push = -climb * leverLimit
    const differential = steer * leverLimit * 0.29
    const lean = -steer * leverLimit * 0.85

    if (controls.shotSequence !== state.shotSequence) {
      state.shotSequence = controls.shotSequence
      state.shotImpulse = 1
    }
    state.shotBrace = MathUtils.damp(state.shotBrace, state.shotImpulse, 36, dt)
    state.shotImpulse *= Math.exp(-dt * 13)

    state.settledSteer = MathUtils.damp(state.settledSteer, steer, 6, dt)
    const correction = steer - state.settledSteer
    const forwardBrace = -climb * 0.095 - Math.abs(steer) * 0.013
    state.steadyPitch = MathUtils.damp(state.steadyPitch, forwardBrace, 7.5, dt)
    pose.spinePitch = state.steadyPitch + breath * 0.012 + state.shotBrace * 0.046
    pose.spineYaw = -state.settledSteer * 0.042
    pose.spineRoll = -state.settledSteer * 0.112
    pose.spineRise = breath * 0.005

    pose.leftPitch = MathUtils.damp(pose.leftPitch, push + differential + breath * 0.003, 13, dt)
    pose.rightPitch = MathUtils.damp(pose.rightPitch, push - differential + breath * 0.003, 10, dt)
    pose.leftRoll = MathUtils.damp(pose.leftRoll, lean - breath * 0.002, 12, dt)
    pose.rightRoll = MathUtils.damp(pose.rightRoll, lean + breath * 0.002, 10, dt)

    // Let the helmet lead turns without carrying the full weight shift of the torso.
    const headLead = MathUtils.clamp(correction, -0.5, 0.5) * 0.064
    const headYaw = -heading * 0.047 - headLead - pose.spineYaw * 0.28
    pose.helmetPitch = MathUtils.damp(pose.helmetPitch, climb * 0.034 - pose.spinePitch * 0.62, 10, dt)
    pose.helmetYaw = MathUtils.damp(pose.helmetYaw, headYaw, 10.5, dt)
    pose.helmetRoll = MathUtils.damp(pose.helmetRoll, -pose.spineRoll * 0.76, 9.5, dt)
    posePilotRig(rig, pose)
  })

  return <primitive object={model} />
}
