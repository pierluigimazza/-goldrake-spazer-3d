import { useGLTF } from '@react-three/drei'
import { createPortal, useThree } from '@react-three/fiber'
import { Bloom, EffectComposer, FXAA, Vignette } from '@react-three/postprocessing'
import { useEffect, useMemo, type ComponentProps } from 'react'
import { Mesh, PMREMGenerator } from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { Actarus } from './Actarus'
import { Combat } from './Combat'
import { FlightCamera, type FlightInputRef } from './flight'
import { Space, SUN_DIRECTION } from './Space'

const cockpitPath = import.meta.env.BASE_URL + 'models/cockpit.glb?v=4'
export const cockpitFieldOfView = 56

// Move the cabin into camera space from the seat's right shoulder.
const cockpitOffset = [-0.32, 0.23, 0.32] as const

function Reflections() {
  const { gl, scene } = useThree()

  useEffect(() => {
    const room = new RoomEnvironment()
    const generator = new PMREMGenerator(gl)
    const environment = generator.fromScene(room, 0.075, 0.1, 100, { size: 128 })
    scene.environment = environment.texture
    scene.environmentIntensity = 0.48
    room.dispose()
    generator.dispose()

    return () => {
      scene.environment = null
      environment.dispose()
    }
  }, [gl, scene])

  return null
}

function Cockpit({ input }: { input: FlightInputRef }) {
  const { scene: source } = useGLTF(cockpitPath)
  const { camera, scene } = useThree()
  const model = useMemo(() => {
    const clone = source.clone(true)
    clone.traverse((object) => {
      if (!(object instanceof Mesh)) return
      const materials = Array.isArray(object.material) ? object.material : [object.material]
      object.receiveShadow = !materials.some(material => material.transparent || /display|emiss/i.test(material.name))
      object.castShadow = object.receiveShadow
    })
    return clone
  }, [source])

  useEffect(() => {
    scene.add(camera)
    return () => {
      scene.remove(camera)
    }
  }, [camera, scene])

  return createPortal(
    <group position={cockpitOffset}>
      <primitive object={model} />
      <Actarus input={input} />
      <directionalLight position={[2.6, 3.3, 1.0]} intensity={1.4} color="#dbe4ff" />
      <pointLight position={[-0.76, 0.18, -0.83]} color="#68bdff" intensity={2.25} distance={5} decay={2} />
      <pointLight position={[1.10, 0.30, -2.68]} color="#ffcb9c" intensity={2.7} distance={5} decay={2} />
    </group>,
    camera,
  )
}

type SceneProps = ComponentProps<typeof Combat> & { onReady: () => void }

export function Scene({ onReady, ...combat }: SceneProps) {
  const { gl } = useThree()
  const hdr = gl.extensions.has('EXT_color_buffer_float')

  useEffect(() => {
    onReady()
  }, [onReady])

  return (
    <>
      <color attach="background" args={['#040713']} />
      <FlightCamera input={combat.input} />
      {hdr && <Reflections />}
      <hemisphereLight args={['#a7c1ed', '#331a34', 0.48]} />
      <directionalLight
        position={SUN_DIRECTION.clone().multiplyScalar(15)}
        color="#ffd5ca"
        intensity={1.8}
        castShadow
        shadow-mapSize={[512, 512]}
        shadow-camera-left={-6}
        shadow-camera-right={6}
        shadow-camera-top={6}
        shadow-camera-bottom={-6}
        shadow-camera-near={1}
        shadow-camera-far={47}
        shadow-normalBias={0.018}
        shadow-bias={-0.00015}
      />
      <Space />
      <Combat {...combat} />
      <Cockpit input={combat.input} />
      {hdr && (
        <EffectComposer multisampling={0} enableNormalPass={false}>
          <Bloom mipmapBlur levels={5} intensity={0.57} luminanceThreshold={0.92} luminanceSmoothing={0.45} />
          <Vignette offset={0.14} darkness={0.50} />
          <FXAA />
        </EffectComposer>
      )}
    </>
  )
}
