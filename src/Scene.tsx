import { useGLTF } from '@react-three/drei'
import { createPortal, useThree } from '@react-three/fiber'
import { Bloom, EffectComposer, FXAA, Vignette } from '@react-three/postprocessing'
import { useEffect, useMemo, type ComponentProps } from 'react'
import { Mesh, PMREMGenerator } from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { Combat } from './Combat'
import { FlightCamera } from './flight'
import { Space, SUN_DIRECTION } from './Space'

const cockpitPath = import.meta.env.BASE_URL + 'models/cockpit.glb'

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

function Cockpit() {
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
    <>
      <primitive object={model} />
      <directionalLight position={[2.8, 3.8, 0.8]} intensity={1.3} color="#c7d7ff" />
      <pointLight position={[-2.1, -0.5, -1.65]} color="#62baff" intensity={3.2} distance={5} decay={2} />
      <pointLight position={[1.3, 0.65, -2.35]} color="#ff9e7d" intensity={4.0} distance={5} decay={2} />
    </>,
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
      <Cockpit />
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
