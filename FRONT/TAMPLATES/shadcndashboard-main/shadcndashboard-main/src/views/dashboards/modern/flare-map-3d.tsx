
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import angolaProvinces from "./angola-provincias.json";

type GeoPoint = [lat: number, lon: number];
type GlobeProps = {
  showGrid: boolean; showLand: boolean; showFlares: boolean; autoRotate: boolean;
  zoom: number; resetKey: number; focusId: string; onSelect: (id: string) => void;
  locations: { slug: string; nome: string; lat: number; lon: number }[];
};

const africa: GeoPoint[] = [[37,-17],[36,-6],[34,3],[32,10],[31,25],[27,33],[21,36],[16,40],[11,42],[4,43],[-3,41],[-10,42],[-17,40],[-23,36],[-29,32],[-34,26],[-35,18],[-30,15],[-24,12],[-18,12],[-13,13],[-10,14],[-7,12],[-5,12],[-4,17],[1,15],[5,12],[5,3],[9,-2],[12,-7],[15,-16],[22,-17],[29,-10],[34,-5]];
export default function FlareGlobe({ showGrid, showLand, showFlares, autoRotate, zoom, resetKey, focusId, onSelect, locations }: GlobeProps) {
  const mount = useRef<HTMLDivElement>(null);
  const controls = useRef<OrbitControls | null>(null);
  const selectRef = useRef(onSelect);
  const zoomRef = useRef(zoom);
  const resetRef = useRef(resetKey);
  useEffect(() => { selectRef.current = onSelect; }, [onSelect]);

  useEffect(() => {
    const host = mount.current;
    if (!host) return;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(37, 1, 0.1, 100);
    camera.position.set(0, 0.18, 6.7);
    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(host.clientWidth, host.clientHeight);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    host.appendChild(renderer.domElement);

    scene.add(new THREE.AmbientLight(0x9abda6, 1.35));
    const key = new THREE.DirectionalLight(0xe4f3dc, 3.1); key.position.set(-3, 2, 5); scene.add(key);
    const rim = new THREE.PointLight(0x55d8bb, 8, 10); rim.position.set(3, -1, -3); scene.add(rim);

    const world = new THREE.Group();
    world.rotation.y = -0.17;
    scene.add(world);
    const radius = 2;
    world.add(new THREE.Mesh(new THREE.SphereGeometry(radius, 72, 56), new THREE.MeshPhongMaterial({
      color: 0x14291e, emissive: 0x06120a, specular: 0x55785e, shininess: 16
    })));
    const point3D = (lat: number, lon: number, r = radius) => {
      const a = THREE.MathUtils.degToRad(lat), b = THREE.MathUtils.degToRad(lon);
      return new THREE.Vector3(r * Math.cos(a) * Math.sin(b), r * Math.sin(a), r * Math.cos(a) * Math.cos(b));
    };
    const line = (coords: GeoPoint[], r: number, color: number, opacity: number, loop = false) => {
      const geometry = new THREE.BufferGeometry().setFromPoints(coords.map(([lat, lon]) => point3D(lat, lon, r)));
      const material = new THREE.LineBasicMaterial({ color, transparent: true, opacity });
      world.add(loop ? new THREE.LineLoop(geometry, material) : new THREE.Line(geometry, material));
    };

    if (showGrid) {
      for (let lat = -75; lat <= 75; lat += 15) {
        const coords: GeoPoint[] = [];
        for (let lon = -180; lon <= 180; lon += 3) coords.push([lat, lon]);
        line(coords, radius + 0.008, lat === 0 ? 0x91b99b : 0x54715e, lat === 0 ? 0.24 : 0.12);
      }
      for (let lon = -180; lon < 180; lon += 15) {
        const coords: GeoPoint[] = [];
        for (let lat = -87; lat <= 87; lat += 3) coords.push([lat, lon]);
        line(coords, radius + 0.008, 0x54715e, 0.12);
      }
    }

    if (showLand) {
      const shape = new THREE.Shape();
      africa.forEach(([lat, lon], i) => i === 0 ? shape.moveTo(lon, lat) : shape.lineTo(lon, lat));
      shape.closePath();
      const geometry = new THREE.ShapeGeometry(shape, 2);
      const position = geometry.getAttribute("position") as THREE.BufferAttribute;
      for (let i = 0; i < position.count; i++) {
        const p = point3D(position.getY(i), position.getX(i), radius + 0.016);
        position.setXYZ(i, p.x, p.y, p.z);
      }
      position.needsUpdate = true;
      geometry.computeVertexNormals();
      world.add(new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
        color: 0x294632, transparent: true, opacity: 0.78, side: THREE.DoubleSide, depthWrite: false
      })));
      line(africa, radius + 0.025, 0x7eae83, 0.66, true);
      // Province outlines from the supplied 21-province GeoJSON (visualization-grade).
      for (const feature of angolaProvinces.features) {
        const polygons = feature.geometry.coordinates;
        for (const polygon of polygons) {
          for (const boundary of polygon) {
            const coords: GeoPoint[] = (boundary as [number, number][]).map(([lon, lat]) => [lat, lon]);
            line(coords, radius + 0.036, 0x8fc69a, 0.62, true);
          }
        }
      }
    }

    // Broad country-level highlight only; it is not an asset location.
    const study = point3D(-11, 13, radius + 0.055);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.135, 0.009, 8, 64), new THREE.MeshBasicMaterial({
      color: 0xc5f36c, transparent: true, opacity: 0.78
    }));
    ring.position.copy(study);
    ring.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), study.clone().normalize());
    world.add(ring);
    const core = new THREE.Mesh(new THREE.SphereGeometry(0.052, 20, 20), new THREE.MeshBasicMaterial({
      color: 0xc5f36c, transparent: true, opacity: 0.75
    }));
    core.position.copy(study); world.add(core);

    const markers = new Map<THREE.Mesh, string>();
    const attentionPulses: THREE.Mesh[] = [];
    if (showFlares) for (const location of locations) {
      const point = point3D(location.lat, location.lon, radius + 0.06);
      const marker = new THREE.Mesh(new THREE.SphereGeometry(0.044, 20, 20), new THREE.MeshBasicMaterial({ color: 0x8ce3c3 }));
      marker.position.copy(point); world.add(marker); markers.set(marker, location.slug);
      const halo = new THREE.Mesh(new THREE.TorusGeometry(0.085, 0.009, 8, 36), new THREE.MeshBasicMaterial({
        color: 0x8ce3c3, transparent: true, opacity: 0.82
      }));
      halo.position.copy(point);
      halo.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), point.clone().normalize());
      world.add(halo);
      for (let i = 0; i < 2; i++) {
        const pulse = new THREE.Mesh(new THREE.TorusGeometry(0.08, 0.006, 8, 40), new THREE.MeshBasicMaterial({ color: 0x8ce3c3, transparent: true, opacity: 0.75 }));
        pulse.position.copy(point);
        pulse.quaternion.copy(halo.quaternion);
        attentionPulses.push(pulse);
        world.add(pulse);
      }
      line([[location.lat, location.lon], [location.lat + 3.5, location.lon + 3]], radius + 0.07, 0x8ce3c3, 0.7);
    }

    const starPositions: number[] = [];
    for (let i = 0; i < 420; i++) {
      const y = Math.random() * 2 - 1, t = Math.random() * Math.PI * 2, r = 4.7 + Math.random() * 3.2;
      const k = Math.sqrt(1 - y * y);
      starPositions.push(r * k * Math.cos(t), r * y, r * k * Math.sin(t));
    }
    const stars = new THREE.BufferGeometry();
    stars.setAttribute("position", new THREE.Float32BufferAttribute(starPositions, 3));
    scene.add(new THREE.Points(stars, new THREE.PointsMaterial({ color: 0xa6bda5, size: 0.012, transparent: true, opacity: 0.58 })));

    const orbit = new OrbitControls(camera, renderer.domElement);
    orbit.enableDamping = true; orbit.dampingFactor = 0.055; orbit.enablePan = false;
    orbit.minDistance = 4.15; orbit.maxDistance = 9; orbit.autoRotate = autoRotate; orbit.autoRotateSpeed = 0.24;
    const focusLocation = locations.find(location => location.slug === focusId);
    const focusCoords = focusLocation ? [focusLocation.lat, focusLocation.lon] as GeoPoint : [-11, 13] as GeoPoint;
    const focusPoint = point3D(focusCoords[0], focusCoords[1]).applyQuaternion(world.quaternion).normalize();
    camera.position.copy(focusPoint.multiplyScalar(focusLocation ? 5.2 : 6.7));
    camera.lookAt(0, 0, 0);
    controls.current = orbit;

    const raycaster = new THREE.Raycaster(), pointer = new THREE.Vector2();
    const pointFromEvent = (e: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      return [...markers.keys()].find(marker => raycaster.intersectObject(marker, false).length > 0) || null;
    };
    const move = (e: PointerEvent) => { renderer.domElement.style.cursor = pointFromEvent(e) ? "pointer" : "grab"; };
    const click = (e: PointerEvent) => { const marker = pointFromEvent(e); if (marker) selectRef.current(markers.get(marker)!); };
    renderer.domElement.addEventListener("pointermove", move);
    renderer.domElement.addEventListener("pointerup", click);

    const resize = new ResizeObserver(() => {
      if (!host.clientWidth || !host.clientHeight) return;
      camera.aspect = host.clientWidth / host.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(host.clientWidth, host.clientHeight);
    });
    resize.observe(host);
    renderer.setAnimationLoop((time) => {
      const pulse=1+0.075*Math.sin(time*0.0018); ring.scale.setScalar(pulse);
      attentionPulses.forEach((p,i)=>{const phase=((time*0.00055+i*0.5)%1);p.scale.setScalar(0.7+phase*2.3);(p.material as THREE.MeshBasicMaterial).opacity=0.78*(1-phase)});
      orbit.update(); renderer.render(scene, camera);
    });

    return () => {
      renderer.setAnimationLoop(null); resize.disconnect(); orbit.dispose();
      renderer.domElement.removeEventListener("pointermove", move);
      renderer.domElement.removeEventListener("pointerup", click);
      scene.traverse((obj) => {
        if (obj instanceof THREE.Mesh || obj instanceof THREE.Line || obj instanceof THREE.Points) {
          obj.geometry.dispose();
          (Array.isArray(obj.material) ? obj.material : [obj.material]).forEach((m) => m.dispose());
        }
      });
      renderer.dispose(); renderer.domElement.remove();
      controls.current = null;
    };
  }, [showGrid, showLand, showFlares, focusId, locations]);

  useEffect(() => { if (controls.current) controls.current.autoRotate = autoRotate; }, [autoRotate]);
  useEffect(() => {
    if (!controls.current) { zoomRef.current = zoom; return; }
    if (zoom > zoomRef.current) controls.current.dollyIn(1.2);
    if (zoom < zoomRef.current) controls.current.dollyOut(1.2);
    controls.current.update(); zoomRef.current = zoom;
  }, [zoom]);
  useEffect(() => {
    if (controls.current && resetKey !== resetRef.current) {
      controls.current.reset(); controls.current.autoRotate = true;
    }
    resetRef.current = resetKey;
  }, [resetKey]);

  return <div className="anoi-globe-canvas" ref={mount} aria-label="Globo 3D interativo centrado em Angola" />;
}

