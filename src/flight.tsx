import { useFrame } from '@react-three/fiber'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { MouseEvent, PointerEvent, RefObject } from 'react'
import { MathUtils, Quaternion, Vector3 } from 'three'
import { weaponIds, type SpacerWeapon } from './SpacerWeapons'
import type { VegaAttack } from './VegaFleet'

// Actarus uses these amplitudes for pose inputs, independent of flight orientation.
export const yawLimit = 0.39
export const pitchLimit = 0.265
export const flightRadius = 108
const flightFrameLimit = 0.15
const pitchSpeed = MathUtils.degToRad(95)
const yawSpeed = MathUtils.degToRad(83)
const rollSpeed = MathUtils.degToRad(140)
const forwardSpeed = 25
const reverseSpeed = 13
const strafeSpeed = 15
const stickDeadzone = 0.08
const bow = new Vector3(0, 0, -1)
const neutralTurn = new Quaternion()
const weaponKeys = new Map(weaponIds.map((id, index) => [`Digit${index + 1}`, id]))
const flightKeys = new Set([
  'KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE',
  'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space',
])

export interface FlightInput {
  active: boolean
  started: boolean
  yaw: number
  pitch: number
  roll: number
  thrust: number
  velocity: Vector3
  trackingTarget: Vector3 | null
  impactFlash: number
  impactKind: VegaAttack | null
  impactDirection: Vector3
  weapon: SpacerWeapon
  stickYaw: number
  stickPitch: number
  keys: Set<string>
  firePointers: Set<number>
  rollLeftPointers: Set<number>
  rollRightPointers: Set<number>
  thrustPointers: Set<number>
  fireQueued: boolean
  shotSequence: number
}

export type FlightInputRef = RefObject<FlightInput>

function isTextInput(target: EventTarget | null) {
  return target instanceof Element
    && target.closest('input, textarea, select, [contenteditable="true"]') !== null
}

function clearStick(input: FlightInput) {
  input.stickYaw = 0
  input.stickPitch = 0
}

function clearInput(input: FlightInput) {
  clearStick(input)
  input.yaw = 0
  input.pitch = 0
  input.roll = 0
  input.thrust = 0
  input.velocity.set(0, 0, 0)
  input.keys.clear()
  input.firePointers.clear()
  input.rollLeftPointers.clear()
  input.rollRightPointers.clear()
  input.thrustPointers.clear()
  input.fireQueued = false
}

function stickCurve(value: number) {
  const magnitude = MathUtils.clamp((Math.abs(value) - stickDeadzone) / (1 - stickDeadzone), 0, 1)
  return Math.sign(value) * magnitude * (0.44 + 0.56 * magnitude * magnitude)
}

function holdButton(input: FlightInput, pointers: Set<number>, onPress?: () => void) {
  const begin = (event: PointerEvent<HTMLElement>) => {
    event.stopPropagation()
    if (!input.active || event.button !== 0) return
    pointers.add(event.pointerId)
    event.currentTarget.setPointerCapture(event.pointerId)
    onPress?.()
  }
  const end = (event: PointerEvent<HTMLElement>) => {
    event.stopPropagation()
    pointers.delete(event.pointerId)
  }

  return {
    onPointerDown: begin,
    onPointerMove: (event: PointerEvent<HTMLElement>) => event.stopPropagation(),
    onPointerUp: end,
    onPointerCancel: end,
    onLostPointerCapture: end,
  }
}

export function useFlightControls(active: boolean) {
  const input = useRef<FlightInput>({
    active,
    started: active,
    yaw: 0,
    pitch: 0,
    roll: 0,
    thrust: 0,
    velocity: new Vector3(),
    trackingTarget: null,
    impactFlash: 0,
    impactKind: null,
    impactDirection: new Vector3(),
    weapon: 'disintegrator',
    stickYaw: 0,
    stickPitch: 0,
    keys: new Set<string>(),
    firePointers: new Set<number>(),
    rollLeftPointers: new Set<number>(),
    rollRightPointers: new Set<number>(),
    thrustPointers: new Set<number>(),
    fireQueued: false,
    shotSequence: 0,
  })
  const controls = input.current
  const touch = useRef({ id: -1, x: 0, y: 0 })
  const [weapon, setWeapon] = useState<SpacerWeapon>(controls.weapon)
  const selectWeapon = useCallback((kind: SpacerWeapon) => {
    input.current.weapon = kind
    setWeapon(kind)
  }, [])

  useLayoutEffect(() => {
    input.current.active = active
    input.current.started ||= active
    if (!active) {
      clearInput(input.current)
      touch.current.id = -1
    }
  }, [active])

  useEffect(() => {
    const keyDown = (event: KeyboardEvent) => {
      if (!input.current.active || event.altKey || event.metaKey
        || event.ctrlKey || isTextInput(event.target)) return
      const weapon = weaponKeys.get(event.code)
      if (weapon) {
        event.preventDefault()
        selectWeapon(weapon)
        return
      }
      if (!flightKeys.has(event.code)) return
      if (event.code === 'Space' && event.target instanceof Element
        && event.target.closest('button, a[href]')) return
      event.preventDefault()
      input.current.keys.add(event.code)
      if (event.code === 'Space' && !event.repeat) input.current.fireQueued = true
    }

    const keyUp = (event: KeyboardEvent) => {
      input.current.keys.delete(event.code)
    }

    const blur = () => {
      clearInput(input.current)
      touch.current.id = -1
    }

    const visibilityChanged = () => {
      if (document.hidden) blur()
    }

    window.addEventListener('keydown', keyDown)
    window.addEventListener('keyup', keyUp)
    window.addEventListener('blur', blur)
    document.addEventListener('visibilitychange', visibilityChanged)
    return () => {
      window.removeEventListener('keydown', keyDown)
      window.removeEventListener('keyup', keyUp)
      window.removeEventListener('blur', blur)
      document.removeEventListener('visibilitychange', visibilityChanged)
    }
  }, [selectWeapon])

  const moveAim = useCallback((event: PointerEvent<HTMLElement>) => {
    const state = input.current
    if (!state.active) return
    if (event.pointerType === 'mouse' && event.target instanceof Element
      && event.target.closest('button, a[href], input, select')) {
      clearStick(state)
      return
    }
    const bounds = event.currentTarget.getBoundingClientRect()
    if (touch.current.id === event.pointerId) {
      const travel = MathUtils.clamp(Math.min(bounds.width, bounds.height) * 0.21, 72, 132)
      state.stickYaw = -stickCurve((event.clientX - touch.current.x) / travel)
      state.stickPitch = -stickCurve((event.clientY - touch.current.y) / travel)
    } else if (event.pointerType === 'mouse' && touch.current.id === -1) {
      const x = (event.clientX - bounds.left) / Math.max(1, bounds.width) * 2 - 1
      const y = (event.clientY - bounds.top) / Math.max(1, bounds.height) * 2 - 1
      state.stickYaw = -stickCurve(x)
      state.stickPitch = -stickCurve(y)
    }
  }, [])

  const beginAim = useCallback((event: PointerEvent<HTMLElement>) => {
    const state = input.current
    if (!state.active || event.button !== 0) return
    if (event.target instanceof Element
      && event.target.closest('button, a[href], input, select')) return
    if (event.pointerType !== 'mouse') {
      if (touch.current.id !== -1) return
      touch.current = { id: event.pointerId, x: event.clientX, y: event.clientY }
      clearStick(state)
    } else {
      moveAim(event)
      state.firePointers.add(event.pointerId)
      state.fireQueued = true
    }
    event.currentTarget.setPointerCapture(event.pointerId)
  }, [moveAim])

  const endAim = useCallback((event: PointerEvent<HTMLElement>) => {
    if (touch.current.id === event.pointerId) {
      touch.current.id = -1
      clearStick(input.current)
    }
    input.current.firePointers.delete(event.pointerId)
  }, [])

  const leaveAim = useCallback((event: PointerEvent<HTMLElement>) => {
    if (event.pointerType === 'mouse' && touch.current.id === -1) clearStick(input.current)
  }, [])

  const buttons = useMemo(() => {
    const fire = holdButton(controls, controls.firePointers, () => { controls.fireQueued = true })
    return {
      fireBindings: {
        ...fire,
        onClick: (event: MouseEvent<HTMLElement>) => {
          event.stopPropagation()
          if (controls.active && event.detail === 0) controls.fireQueued = true
        },
      },
      rollLeftBindings: holdButton(controls, controls.rollLeftPointers),
      rollRightBindings: holdButton(controls, controls.rollRightPointers),
      thrustBindings: holdButton(controls, controls.thrustPointers),
    }
  }, [controls])

  return {
    input,
    weapon,
    selectWeapon,
    aimBindings: {
      onPointerDown: beginAim,
      onPointerMove: moveAim,
      onPointerLeave: leaveAim,
      onPointerUp: endAim,
      onPointerCancel: endAim,
      onLostPointerCapture: endAim,
    },
    ...buttons,
  }
}

export function axis(keys: Set<string>, positive: string, negative: string) {
  return Number(keys.has(positive)) - Number(keys.has(negative))
}

function integrateDrive(velocity: Vector3, target: Vector3, response: number, dt: number, step: Vector3) {
  const blend = -Math.expm1(-response * dt)
  step.copy(velocity).sub(target).multiplyScalar(blend / response).addScaledVector(target, dt)
  velocity.lerp(target, blend)
}

export function FlightCamera({ input }: { input: FlightInputRef }) {
  const flight = useMemo(() => ({
    angularVelocity: new Vector3(),
    angularTarget: new Vector3(),
    rotationStep: new Vector3(),
    localVelocity: new Vector3(),
    localTarget: new Vector3(),
    travel: new Vector3(),
    travelRotation: new Quaternion(),
    turn: new Quaternion(),
    previousPosition: new Vector3(),
    trackingDirection: new Vector3(),
    trackingInverse: new Quaternion(),
  }), [])

  useFrame(({ camera }, delta) => {
    const controls = input.current
    const { angularVelocity, localVelocity, angularTarget, localTarget, rotationStep, travel,
      travelRotation, turn, previousPosition, trackingDirection, trackingInverse } = flight
    if (!controls.active) {
      angularVelocity.set(0, 0, 0)
      localVelocity.set(0, 0, 0)
      controls.velocity.set(0, 0, 0)
      return
    }

    const dt = Math.min(delta, flightFrameLimit)
    if (dt <= 0) return

    const tracking = controls.trackingTarget
    const pitch = tracking ? 0 : axis(controls.keys, 'ArrowUp', 'ArrowDown') || controls.stickPitch
    const yaw = tracking ? 0 : axis(controls.keys, 'ArrowLeft', 'ArrowRight') || controls.stickYaw
    const roll = axis(controls.keys, 'KeyE', 'KeyQ')
      || (Number(controls.rollRightPointers.size > 0) - Number(controls.rollLeftPointers.size > 0))
    const thrust = axis(controls.keys, 'KeyW', 'KeyS') || Number(controls.thrustPointers.size > 0)
    const strafe = axis(controls.keys, 'KeyD', 'KeyA')

    if (tracking) angularVelocity.set(0, 0, angularVelocity.z)
    angularTarget.set(pitch * pitchSpeed, yaw * yawSpeed, -roll * rollSpeed)
    integrateDrive(angularVelocity, angularTarget, 15, dt, rotationStep)
    controls.pitch = angularVelocity.x / pitchSpeed * pitchLimit
    controls.yaw = angularVelocity.y / yawSpeed * yawLimit
    controls.roll = -angularVelocity.z / rollSpeed
    controls.thrust = thrust

    travelRotation.copy(camera.quaternion)
    const angle = rotationStep.length()
    if (angle > 1e-9) {
      // Multiply in local craft space. Attitude remains continuous through vertical and inverted flight.
      rotationStep.multiplyScalar(1 / angle)
      travelRotation.multiply(turn.setFromAxisAngle(rotationStep, angle * 0.5))
      camera.quaternion.multiply(turn.setFromAxisAngle(rotationStep, angle)).normalize()
    }

    localTarget.set(strafe * strafeSpeed, 0, -thrust * (thrust < 0 ? reverseSpeed : forwardSpeed))
    integrateDrive(localVelocity, localTarget, 7.2, dt, travel)
    previousPosition.copy(camera.position)
    camera.position.add(travel.applyQuaternion(travelRotation))
    if (camera.position.lengthSq() > flightRadius * flightRadius) camera.position.setLength(flightRadius)
    controls.velocity.copy(camera.position).sub(previousPosition).divideScalar(dt)

    if (tracking && trackingDirection.copy(tracking).sub(camera.position).lengthSq() > 1e-10) {
      // Transport the local axes through the look correction, preserving bank through vertical passes.
      trackingDirection.normalize().applyQuaternion(trackingInverse.copy(camera.quaternion).invert())
      turn.setFromUnitVectors(bow, trackingDirection)
      turn.slerp(neutralTurn, Math.exp(-dt * 13))
      camera.quaternion.multiply(turn).normalize()
      controls.pitch = MathUtils.clamp(2 * turn.x / (dt * pitchSpeed), -1, 1) * pitchLimit
      controls.yaw = MathUtils.clamp(2 * turn.y / (dt * yawSpeed), -1, 1) * yawLimit
    }
    camera.updateMatrixWorld()
  }, -100)

  return null
}
