
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import worldCountriesJson from "@/data/world-countries.json";

type GeoPoint = [lat: number, lon: number];
type ProvinceFeature = { id?: string; properties?: { nome?: string }; geometry: { type: "Polygon" | "MultiPolygon"; coordinates: number[][][][] | number[][][] } };
type WorldFeature = { properties: { continent?: string; name?: string; iso3?: string }; geometry: { type: "Polygon" | "MultiPolygon"; coordinates: any } };
const worldCountries = worldCountriesJson as unknown as { features: WorldFeature[] };
type GlobeProps = {
  showGrid: boolean; showLand: boolean; showFlares: boolean; autoRotate: boolean;
  zoom: number; resetKey: number; focusId: string; onSelect: (id: string) => void;
  locations: { slug: string; nome: string; lat: number; lon: number; volume_mm3?: number }[];
  provinces: ProvinceFeature[];
};

const createWorldTexture = () => {
  const canvas = document.createElement("canvas");
  canvas.width = 2048;
  canvas.height = 1024;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Não foi possível criar a textura do globo.");
  context.fillStyle = "#e8ede9";
  context.fillRect(0, 0, canvas.width, canvas.height);
  const project = (lon: number, lat: number): [number, number] => [
    ((lon + 180) / 360) * canvas.width,
    ((90 - lat) / 180) * canvas.height,
  ];
  for (const feature of worldCountries.features) {
    const polygons = (feature.geometry.type === "Polygon" ? [feature.geometry.coordinates] : feature.geometry.coordinates) as [number, number][][][];
    const isAfrica = feature.properties.continent === "Africa";
    context.beginPath();
    for (const polygon of polygons) for (const ring of polygon) {
      ring.forEach(([lon, lat], index) => {
        const [x, y] = project(lon, lat);
        if (index === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      });
      context.closePath();
    }
    context.fillStyle = isAfrica ? "#326542" : "#aeb5b1";
    context.strokeStyle = isAfrica ? "#f2f5ee" : "#f5f6f2";
    context.lineWidth = isAfrica ? 2 : 1.4;
    context.fill("evenodd");
    context.stroke();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  texture.offset.x = 0.25;
  texture.needsUpdate = true;
  return texture;
};
const point3D = (lat: number, lon: number, radius = 2) => {
  const a = THREE.MathUtils.degToRad(lat), b = THREE.MathUtils.degToRad(lon);
  return new THREE.Vector3(radius * Math.cos(a) * Math.sin(b), radius * Math.sin(a), radius * Math.cos(a) * Math.cos(b));
};
export default function FlareGlobe({ showGrid, showLand, showFlares, autoRotate, zoom, resetKey, focusId, onSelect, locations, provinces }: GlobeProps) {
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
    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
    camera.position.set(0, 0.18, 6.7);
    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(host.clientWidth, host.clientHeight);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    host.appendChild(renderer.domElement);

    scene.add(new THREE.AmbientLight(0xe5eee8, 1.15));
    const key = new THREE.DirectionalLight(0xffffff, 1.45); key.position.set(-3, 2, 5); scene.add(key);
    const rim = new THREE.PointLight(0x75bd9c, 1.05, 10); rim.position.set(3, -1, -3); scene.add(rim);

    const world = new THREE.Group();
    world.rotation.y = -0.17;
    scene.add(world);
    const radius = 2;
    const worldTexture = createWorldTexture();
    world.add(new THREE.Mesh(new THREE.SphereGeometry(radius, 112, 80), new THREE.MeshPhongMaterial({
      map: worldTexture, specular: 0x65756b, shininess: 13
    })));
    world.add(new THREE.Mesh(new THREE.SphereGeometry(radius + 0.055, 72, 56), new THREE.MeshBasicMaterial({
      color: 0x8bc9aa, transparent: true, opacity: 0.1, side: THREE.BackSide, depthWrite: false
    })));
    const line = (coords: GeoPoint[], r: number, color: number, opacity: number, loop = false) => {
      const geometry = new THREE.BufferGeometry().setFromPoints(coords.map(([lat, lon]) => point3D(lat, lon, r)));
      const material = new THREE.LineBasicMaterial({ color, transparent: true, opacity });
      world.add(loop ? new THREE.LineLoop(geometry, material) : new THREE.Line(geometry, material));
    };

    if (showGrid) {
      for (let lat = -75; lat <= 75; lat += 15) {
        const coords: GeoPoint[] = [];
        for (let lon = -180; lon <= 180; lon += 3) coords.push([lat, lon]);
        line(coords, radius + 0.009, lat === 0 ? 0x64766b : 0x8b9990, lat === 0 ? 0.25 : 0.18);
      }
      for (let lon = -180; lon < 180; lon += 15) {
        const coords: GeoPoint[] = [];
        for (let lat = -87; lat <= 87; lat += 3) coords.push([lat, lon]);
        line(coords, radius + 0.009, 0x8b9990, 0.18);
      }
    }

    if (showLand) {
      // Province boundaries come from the ANOI API and sit on the real globe.
      for (const feature of provinces) {
        const polygons = feature.geometry.type === "Polygon" ? [feature.geometry.coordinates] : feature.geometry.coordinates;
        for (const polygon of polygons) for (const boundary of polygon) {
          const coords: GeoPoint[] = (boundary as [number, number][]).map(([lon, lat]) => [lat, lon]);
          line(coords, radius + 0.018, 0xffffff, 0.86, true);
        }
      }
    }

    const markers = new Map<THREE.Mesh, string>();
    const attentionPulses: THREE.Mesh[] = [];
    if (showFlares) for (const location of locations) {
      const point = point3D(location.lat, location.lon, radius + 0.06);
      const selected = location.slug === focusId;
      const marker = new THREE.Mesh(new THREE.SphereGeometry(selected ? 0.044 : 0.032, 20, 20), new THREE.MeshBasicMaterial({ color: selected ? 0xffcf75 : 0x8ce3c3 }));
      marker.position.copy(point); world.add(marker); markers.set(marker, location.slug);
      const halo = new THREE.Mesh(new THREE.TorusGeometry(selected ? 0.085 : 0.055, selected ? 0.009 : 0.005, 8, 36), new THREE.MeshBasicMaterial({ color: selected ? 0xffcf75 : 0x8ce3c3, transparent: true, opacity: selected ? 0.82 : 0.26 }));
      halo.position.copy(point);
      halo.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), point.clone().normalize());
      world.add(halo);
      if (selected) for (let i = 0; i < 2; i++) {
        const pulse = new THREE.Mesh(new THREE.TorusGeometry(0.08, 0.006, 8, 40), new THREE.MeshBasicMaterial({ color: 0xffcf75, transparent: true, opacity: 0.75 }));
        pulse.position.copy(point); pulse.quaternion.copy(halo.quaternion); attentionPulses.push(pulse); world.add(pulse);
      }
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

    const focusLocation = locations.find(location => location.slug === focusId);
    const focusPoint = point3D(focusLocation?.lat ?? -11, focusLocation?.lon ?? 13).applyQuaternion(world.quaternion).normalize();
    camera.position.copy(focusPoint.multiplyScalar(focusLocation ? 7 : 6.7));
    camera.lookAt(0, 0, 0);
    const orbit = new OrbitControls(camera, renderer.domElement);
    orbit.enableDamping = true; orbit.dampingFactor = 0.055; orbit.enablePan = false;
    orbit.minDistance = 4.15; orbit.maxDistance = 9; orbit.autoRotate = false; orbit.autoRotateSpeed = 0.24;
    orbit.saveState();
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
      attentionPulses.forEach((pulse, i) => { const phase = (time * 0.00055 + i * 0.5) % 1; pulse.scale.setScalar(0.7 + phase * 2.3); (pulse.material as THREE.MeshBasicMaterial).opacity = 0.78 * (1 - phase); });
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
      worldTexture.dispose(); renderer.dispose(); renderer.domElement.remove();
      controls.current = null;
    };
  }, [showGrid, showLand, showFlares, focusId, locations, provinces]);

  useEffect(() => { if (controls.current) controls.current.autoRotate = autoRotate; }, [autoRotate]);
  useEffect(() => {
    if (!controls.current) { zoomRef.current = zoom; return; }
    if (zoom > zoomRef.current) controls.current.dollyIn(1.2);
    if (zoom < zoomRef.current) controls.current.dollyOut(1.2);
    controls.current.update(); zoomRef.current = zoom;
  }, [zoom]);
  useEffect(() => {
    if (controls.current && resetKey !== resetRef.current) {
      controls.current.reset(); controls.current.autoRotate = autoRotate;
    }
    resetRef.current = resetKey;
  }, [resetKey,autoRotate]);

  return <div className="anoi-globe-canvas" ref={mount} aria-label="Globo 3D centrado no local com maior queima ou no foco seleccionado" />;
}
