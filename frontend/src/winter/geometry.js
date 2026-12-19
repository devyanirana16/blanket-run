import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

export function seededRandom(seed) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

// Bake parts of a model into one draw call, keeping their individual colours.
export class Model {
  constructor() { this.parts = []; }

  add(geometry, color, at = [0, 0, 0], scale = [1, 1, 1], rotation = [0, 0, 0]) {
    const quaternion = rotation.isQuaternion ? rotation : new THREE.Quaternion().setFromEuler(new THREE.Euler(...rotation));
    geometry.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(...at), quaternion, new THREE.Vector3(...scale)));
    geometry.deleteAttribute('uv');
    const flat = geometry.index ? geometry.toNonIndexed() : geometry;
    const tint = new THREE.Color(color);
    const colors = new Float32Array(flat.attributes.position.count * 3);
    for (let i = 0; i < colors.length; i += 3) tint.toArray(colors, i);
    flat.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    this.parts.push(flat);
    if (flat !== geometry) geometry.dispose();
  }

  box(at, size, color, rotation) { this.add(new THREE.BoxGeometry(1, 1, 1), color, at, size, rotation); }
  oval(at, size, color, rotation) { this.add(new THREE.SphereGeometry(1, 12, 8), color, at, size, rotation); }

  beam(from, to, radius, color, sides = 8) {
    const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to);
    const direction = b.clone().sub(a);
    const rotation = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction.clone().normalize());
    this.add(new THREE.CylinderGeometry(radius, radius, direction.length(), sides), color,
      a.lerp(b, .5).toArray(), [1, 1, 1], rotation);
  }

  geometry() {
    const result = mergeGeometries(this.parts);
    this.parts.forEach(part => part.dispose());
    this.parts = [];
    return result;
  }

  mesh() {
    return new THREE.Mesh(this.geometry(), new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide}));
  }
}

// Adjacent facets can have different snow cover and light.
export class Facets {
  constructor() { this.vertices = []; this.colors = []; }
  face(a, b, c, tint) {
    this.vertices.push(...a, ...b, ...c);
    const color = new THREE.Color(tint);
    for (let i = 0; i < 3; i++) this.colors.push(color.r, color.g, color.b);
  }
  geometry() {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(this.vertices, 3));
    geometry.setAttribute('color', new THREE.Float32BufferAttribute(this.colors, 3));
    geometry.computeVertexNormals();
    return geometry;
  }
}
