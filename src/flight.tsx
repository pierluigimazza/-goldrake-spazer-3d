import { useFrame } from '@react-three/fiber'
import { useCallback, useEffect, useRef } from 'react'
import type { MouseEvent, PointerEvent, RefObject } from 'react'
import { MathUtils } from 'three'

export const yawLimit = 0.39
export const pitchLimit = 0.265
const flightKeys = new Set([
  'KeyW', 'KeyA', 'KeyS', 'KeyD',
  'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space',
])

export interface FlightInput {
  active: boolean
  started: boolean
  yaw: number
  pitch: number
  keys: Set<string>
  firePointers: Set<number>
  fireQueued: boolean
  shotSequence: number
}

export type FlightInputRef = RefObject<FlightInput>

function isTextInput(target: EventTarget | null) {
  return target instanceof HTMLElement
    && target.closest('input, textarea, select, [contenteditable="true"]') !== null
}

function clearInput(input: FlightInput) {
  input.keys.clear()
  input.firePointers.clear()
  input.fireQueued = false
}

export function useFlightControls(active: boolean) {
  const input = useRef<FlightInput>({
    active,
    started: active,
    yaw: 0,
    pitch: 0,
    keys: new Set(),
    firePointers: new Set(),
    fireQueued: false,
    shotSequence: 0,
  })
  const touch = useRef({ id: -1, x: 0, y: 0 })

  useEffect(() => {
    input.current.active = active
    input.current.started ||= active
    if (!active) {
      clearInput(input.current)
      touch.current.id = -1
    }
  }, [active])

  useEffect(() => {
    const keyDown = (event: KeyboardEvent) => {
      if (!input.current.active || !flightKeys.has(event.code) || event.altKey || event.metaKey
        || event.ctrlKey || isTextInput(event.target)) return
      if (event.code === 'Space' && event.target instanceof HTMLElement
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
  }, [])

  const moveAim = useCallback((event: PointerEvent<HTMLElement>) => {
    if (!input.current.active) return
    const bounds = event.currentTarget.getBoundingClientRect()
    if (touch.current.id === event.pointerId) {
      const rate = 1.65 / Math.max(360, Math.min(bounds.width, bounds.height))
      input.current.yaw = MathUtils.clamp(
        input.current.yaw - (event.clientX - touch.current.x) * rate, -yawLimit, yawLimit,
      )
      input.current.pitch = MathUtils.clamp(
        input.current.pitch + (touch.current.y - event.clientY) * rate, -pitchLimit, pitchLimit,
      )
      touch.current.x = event.clientX
      touch.current.y = event.clientY
    } else if (event.pointerType === 'mouse') {
      const x = MathUtils.clamp((event.clientX - bounds.left) / bounds.width * 2 - 1, -1, 1)
      const y = MathUtils.clamp((event.clientY - bounds.top) / bounds.height * 2 - 1, -1, 1)
      input.current.yaw = -x * yawLimit
      input.current.pitch = -y * pitchLimit
    }
  }, [])

  const beginAim = useCallback((event: PointerEvent<HTMLElement>) => {
    if (!input.current.active || event.button !== 0) return
    if (event.target instanceof HTMLElement
      && event.target.closest('button, a[href], input, select')) return
    if (event.pointerType !== 'mouse') {
      if (touch.current.id !== -1) return
      touch.current = { id: event.pointerId, x: event.clientX, y: event.clientY }
    } else {
      moveAim(event)
      input.current.firePointers.add(event.pointerId)
      input.current.fireQueued = true
    }
    event.currentTarget.setPointerCapture(event.pointerId)
  }, [moveAim])

  const endAim = useCallback((event: PointerEvent<HTMLElement>) => {
    if (touch.current.id === event.pointerId) touch.current.id = -1
    input.current.firePointers.delete(event.pointerId)
  }, [])

  const beginFire = useCallback((event: PointerEvent<HTMLElement>) => {
    event.stopPropagation()
    if (!input.current.active || event.button !== 0) return
    input.current.firePointers.add(event.pointerId)
    input.current.fireQueued = true
    event.currentTarget.setPointerCapture(event.pointerId)
  }, [])

  const endFire = useCallback((event: PointerEvent<HTMLElement>) => {
    event.stopPropagation()
    input.current.firePointers.delete(event.pointerId)
  }, [])

  const moveFire = useCallback((event: PointerEvent<HTMLElement>) => {
    if (input.current.firePointers.has(event.pointerId) && event.pointerType !== 'mouse') {
      event.stopPropagation()
    }
  }, [])

  const clickFire = useCallback((event: MouseEvent<HTMLElement>) => {
    event.stopPropagation()
    if (input.current.active && event.detail === 0) input.current.fireQueued = true
  }, [])

  return {
    input,
    aimBindings: {
      onPointerDown: beginAim,
      onPointerMove: moveAim,
      onPointerUp: endAim,
      onPointerCancel: endAim,
      onLostPointerCapture: endAim,
    },
    fireBindings: {
      onPointerDown: beginFire,
      onPointerMove: moveFire,
      onPointerUp: endFire,
      onPointerCancel: endFire,
      onLostPointerCapture: endFire,
      onClick: clickFire,
    },
  }
}

export function axis(keys: Set<string>, positive: string, negative: string) {
  return Number(keys.has(positive)) - Number(keys.has(negative))
}

export function FlightCamera({ input }: { input: FlightInputRef }) {
  const flight = useRef({ x: 0, z: 0, roll: 0, yaw: 0, pitch: 0, time: 0 })

  useFrame(({ camera }, delta) => {
    const state = flight.current
    const controls = input.current
    if (controls.started && !controls.active) return
    const dt = Math.min(delta, 0.05)
    state.time += dt

    const lateral = axis(controls.keys, 'KeyD', 'KeyA')
    const thrust = axis(controls.keys, 'KeyW', 'KeyS')
    const aimYaw = axis(controls.keys, 'ArrowLeft', 'ArrowRight')
    const aimPitch = axis(controls.keys, 'ArrowUp', 'ArrowDown')
    controls.yaw = MathUtils.clamp(controls.yaw + aimYaw * dt * 0.48, -yawLimit, yawLimit)
    controls.pitch = MathUtils.clamp(controls.pitch + aimPitch * dt * 0.4, -pitchLimit, pitchLimit)

    state.x = MathUtils.clamp(state.x + lateral * dt * 4.8, -8, 8)
    state.z = MathUtils.clamp(state.z - thrust * dt * 6.2, -8, 5)
    state.yaw = MathUtils.damp(state.yaw, controls.yaw, 10.5, dt)
    state.pitch = MathUtils.damp(state.pitch, controls.pitch, 10.5, dt)
    state.roll = MathUtils.damp(state.roll, lateral * -0.035 + (controls.yaw - state.yaw) * 0.1, 4.3, dt)

    camera.position.x = MathUtils.damp(camera.position.x, state.x, 4.3, dt)
    camera.position.y = Math.sin(state.time * 0.58) * 0.065
    camera.position.z = MathUtils.damp(camera.position.z, state.z, 4.1, dt)
    camera.rotation.set(state.pitch, state.yaw, state.roll, 'YXZ')
    camera.updateMatrixWorld()
  }, -100)

  return null
}
