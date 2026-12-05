import { DoubleSide, Mesh, ShaderMaterial, type Group, type Material } from 'three'

const opticsVertex = /* glsl */ `
  varying vec2 vPaneUv;
  varying vec3 vEye;
  varying vec3 vSurfaceNormal;

  void main() {
    vec4 viewPosition = modelViewMatrix * vec4(position, 1.0);
    vPaneUv = uv;
    vEye = -viewPosition.xyz;
    vSurfaceNormal = normalMatrix * normal;
    gl_Position = projectionMatrix * viewPosition;
  }
`

const glassFragment = /* glsl */ `
  uniform float uMaxOpacity;
  varying vec2 vPaneUv;
  varying vec3 vEye;
  varying vec3 vSurfaceNormal;

  float edgeDistanceSquared(vec2 p, vec2 a, vec2 b) {
    vec2 edge = b - a;
    vec2 delta = p - a - edge * clamp(dot(p - a, edge) / dot(edge, edge), 0.0, 1.0);
    return dot(delta, delta);
  }

  void main() {
    float angle = abs(dot(normalize(vEye), normalize(vSurfaceNormal)));
    float fresnel = 0.042 + 0.958 * pow(1.0 - clamp(angle, 0.0, 1.0), 5.0);

    // Match the five exposed segments of the pane's UV outline. The lower
    // edge tucks under the instruments and carries no perimeter reflection.
    vec2 metric = vec2(2.04, 1.0);
    vec2 p = vPaneUv * metric;
    vec2 a = vec2(0.098, 1.015) * metric;
    vec2 b = vec2(0.122, 0.351) * metric;
    vec2 c = vec2(0.281, 0.023) * metric;
    vec2 d = vec2(0.737, 0.023) * metric;
    vec2 e = vec2(0.909, 0.351) * metric;
    vec2 f = vec2(0.935, 1.015) * metric;
    float rimSquared = min(edgeDistanceSquared(p, a, b), edgeDistanceSquared(p, b, c));
    rimSquared = min(rimSquared, edgeDistanceSquared(p, c, d));
    rimSquared = min(rimSquared, min(edgeDistanceSquared(p, d, e), edgeDistanceSquared(p, e, f)));
    float rim = sqrt(rimSquared);

    float left = 1.0 - smoothstep(0.12, 0.42, vPaneUv.x);
    float right = smoothstep(0.59, 0.96, vPaneUv.x);
    float lowerFade = 1.0 - smoothstep(0.61, 0.90, vPaneUv.y);
    float edgeLight = exp(-22.0 * rim) * (0.036 + 0.034 * left + 0.021 * right);
    float softReflection = exp(-7.3 * rim) * (0.006 + 0.011 * fresnel);
    vec3 glass = mix(vec3(0.11, 0.21, 0.32), vec3(0.27, 0.47, 0.71), left);
    glass = mix(glass, vec3(0.24, 0.29, 0.41), right * 0.8);
    float opacity = lowerFade * (0.005 + 0.075 * fresnel + edgeLight + softReflection);
    gl_FragColor = vec4(glass, min(uMaxOpacity, opacity));
    #include <colorspace_fragment>
  }
`

const reflectionFragment = /* glsl */ `
  uniform float uMaxOpacity;
  varying vec2 vPaneUv;
  varying vec3 vEye;
  varying vec3 vSurfaceNormal;

  void main() {
    float angle = abs(dot(normalize(vEye), normalize(vSurfaceNormal)));
    // Feather the authored narrow reflection streaks in both directions.
    float along = smoothstep(0.0, 0.23, vPaneUv.x) * (1.0 - smoothstep(0.68, 1.0, vPaneUv.x));
    float across = 4.0 * vPaneUv.y * (1.0 - vPaneUv.y);
    float strength = along * across * across * (0.078 + 0.04 * (1.0 - angle));
    gl_FragColor = vec4(0.31, 0.52, 0.77, min(uMaxOpacity, strength));
    #include <colorspace_fragment>
  }
`

/** Apply glazing optics to a cockpit instance whose meshes came from clone(true). */
export function configureWindscreen(model: Group) {
  const optics = new Map<string, ShaderMaterial>()
  const original: { mesh: Mesh; material: Mesh['material'] }[] = []

  const replace = (material: Material) => {
    if (material.name !== 'Canopy glass' && material.name !== 'Canopy reflections') return material
    const matching = optics.get(material.name)
    if (matching) return matching

    const maxOpacity = 0.11
    const glazing = new ShaderMaterial({
      name: material.name,
      vertexShader: opticsVertex,
      fragmentShader: material.name === 'Canopy glass' ? glassFragment : reflectionFragment,
      uniforms: { uMaxOpacity: { value: maxOpacity } },
      side: DoubleSide,
      transparent: true,
      opacity: maxOpacity,
      depthWrite: false,
      forceSinglePass: true,
      toneMapped: false,
    })
    optics.set(material.name, glazing)
    return glazing
  }

  model.traverse((object) => {
    if (!(object instanceof Mesh)) return
    const current = object.material
    const list = Array.isArray(current) ? current : [current]
    const configured = list.map(replace)
    if (list.every((material, index) => material === configured[index])) return
    original.push({ mesh: object, material: current })
    object.material = Array.isArray(current) ? configured : configured[0]
  })

  return () => {
    for (const { mesh, material } of original) mesh.material = material
    for (const material of optics.values()) material.dispose()
  }
}
