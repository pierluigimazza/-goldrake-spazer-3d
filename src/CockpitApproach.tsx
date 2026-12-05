import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import type { RefObject } from 'react'
import { CubicBezierCurve3, MathUtils, Matrix4, Vector3 } from 'three'
import type { Group } from 'three'

export type CockpitPhase = 'exterior' | 'entering' | 'flight'

interface CockpitApproachProps {
  phase: CockpitPhase
  assembly: RefObject<Group | null>
  exteriorOnly: RefObject<Group | null>
  interiorOnly: RefObject<Group | null>
  shade: RefObject<HTMLDivElement | null>
  onEntered: () => void
}

const approachSeconds = 1.84
const swapPoint = 0.70
const up = new Vector3(0, 1, 0)
const flightEye = new Vector3(0.32, -0.23, -0.32)
const flightAim = new Vector3(0.32, -0.23, -4.4)
const interiorEye = new Vector3(0.395, -0.17, 0.04)
const interiorAim = new Vector3(0.32, -0.205, -4.4)
const exteriorEyePath = new CubicBezierCurve3(
  new Vector3(1.98, 0.54, -4.25),
  new Vector3(1.96, 0.49, -3.76),
  new Vector3(1.91, 0.19, -2.36),
  new Vector3(1.58, -0.07, -1.35),
)
const exteriorAimPath = new CubicBezierCurve3(
  new Vector3(0, -0.985, -2.05),
  new Vector3(0.03, -0.88, -2.14),
  new Vector3(0.08, -0.52, -2.23),
  new Vector3(0.14, -0.39, -2.38),
)

function placeAssembly(group: Group, eye: Vector3, aim: Vector3, basis: Matrix4) {
  // The assembly is camera-local. Apply the inverse of the virtual camera pose.
  group.quaternion.setFromRotationMatrix(basis.lookAt(eye, aim, up)).invert()
  group.position.copy(eye).negate().applyQuaternion(group.quaternion)
}

function setShade(shade: HTMLDivElement | null, opacity: number) {
  if (!shade) return
  const cssOpacity = String(opacity)
  if (shade.style.opacity !== cssOpacity) shade.style.opacity = cssOpacity
}

export function CockpitApproach({
  phase, assembly, exteriorOnly, interiorOnly, shade, onEntered,
}: CockpitApproachProps) {
  const approach = useRef<{ phase: CockpitPhase | null; elapsed: number; notified: boolean }>({
    phase: null,
    elapsed: 0,
    notified: false,
  })
  const { eye, aim, basis } = useMemo(() => ({
    eye: new Vector3(),
    aim: new Vector3(),
    basis: new Matrix4(),
  }), [])

  useFrame((_, delta) => {
    const group = assembly.current
    const exterior = exteriorOnly.current
    const interior = interiorOnly.current
    if (!group || !exterior || !interior) return

    const state = approach.current
    const newPhase = state.phase !== phase
    if (newPhase) {
      state.phase = phase
      state.elapsed = 0
      state.notified = false
    }

    const previousProgress = state.elapsed / approachSeconds
    if (phase === 'entering' && !newPhase) {
      state.elapsed = Math.min(approachSeconds, state.elapsed + delta)
    }

    let progress = phase === 'flight' ? 1 : state.elapsed / approachSeconds
    // Keep the swap covered even if a slow frame crosses the whole fade.
    if (phase === 'entering' && previousProgress < swapPoint && progress >= swapPoint) {
      progress = swapPoint
    }
    const inside = progress >= swapPoint

    exterior.visible = !inside
    interior.visible = inside

    if (progress === 1) {
      group.position.copy(flightEye).negate()
      group.quaternion.identity()
      setShade(shade.current, 0)
      if (phase === 'entering' && !state.notified) {
        state.notified = true
        onEntered()
      }
      return
    }

    if (inside) {
      const dolly = MathUtils.smoothstep(progress, swapPoint, 1)
      eye.lerpVectors(interiorEye, flightEye, dolly)
      aim.lerpVectors(interiorAim, flightAim, dolly)
    } else {
      const orbit = MathUtils.smoothstep(progress, 0, swapPoint)
      exteriorEyePath.getPoint(orbit, eye)
      exteriorAimPath.getPoint(orbit, aim)
    }

    placeAssembly(group, eye, aim, basis)
    const cover = MathUtils.smoothstep(progress, 0.55, 0.67)
    const uncover = MathUtils.smoothstep(progress, 0.73, 0.94)
    setShade(shade.current, cover * (1 - uncover))
  })

  return null
}
