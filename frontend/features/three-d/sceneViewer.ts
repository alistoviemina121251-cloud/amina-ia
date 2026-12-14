import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader, type GLTF } from "three/addons/loaders/GLTFLoader.js";
import { clone as cloneSkinned } from "three/addons/utils/SkeletonUtils.js";
import type { Animation3D, CameraKey, Lighting } from "@/lib/types";

/**
 * Vue 3D interactive (three.js). Elle affiche les modèles construits par Blender et suit le même plan de tournage
 * que lui : mêmes positions, mêmes trajets de caméra, même soleil. Le rendu final reste celui de Blender.
 *
 * Repères : AMINA et Blender ont z vers le haut ; three.js a y vers le haut, d'où (x, y, z) → (x, z, -y).
 */

export type ViewerItem = {
  key: string;
  /** null : Blender construit encore ce modèle ; le précédent reste affiché. */
  url: string | null;
  /** Objets : leur type, pour savoir s'ils éclairent la scène. */
  kind?: string;
  x: number;
  y: number;
  z: number;
  rotation: number;
  scale: number;
  /** Couleurs choisies, par nom de champ. */
  colors: Record<string, string>;
  /** Personnages seulement. */
  animation?: Animation3D;
  travel?: number;
};

export type ViewerScene = {
  /** null : simple sol uni. undefined : décor en construction, le précédent reste affiché. */
  environmentUrl: string | null | undefined;
  lighting: Lighting;
  items: ViewerItem[];
  /** null : pas de plan de caméra (atelier de personnages). */
  shot: { keys: CameraKey[]; fps: number; frames: number } | null;
};

export type ViewerEvents = {
  onSelect?: (key: string | null) => void;
  onMove?: (key: string, x: number, y: number) => void;
  onTime?: (seconds: number) => void;
};

type Loaded = {
  item: ViewerItem;
  url: string | null;
  group: THREE.Group;
  model: THREE.Object3D | null;
  grip: THREE.Mesh;
  mixer: THREE.AnimationMixer | null;
  clips: THREE.AnimationClip[];
  current: string | null;
};

const FOG_START = 12;
const FOG_DEPTH = 150;
// Blender applique AgX avec le réglage « Medium High Contrast ». three.js n'a que la version neutre : on ajoute le contraste.
THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace(
  "vec3 CustomToneMapping( vec3 color ) { return color; }",
  /* glsl */ `vec3 CustomToneMapping( vec3 color ) {
    color = max(AgXToneMapping(color), vec3(0.0));
    color = 0.18 * pow(color / 0.18, vec3(1.22));
    float grey = dot(color, vec3(0.2126, 0.7152, 0.0722));
    return clamp(mix(vec3(grey), color, 1.12), 0.0, 1.0);
  }`,
);
const GLOW: Record<string, { offset: [number, number, number]; power: number; color: string | null; always: boolean }> = {
  // Mêmes valeurs que PROP_LIGHTS dans engine/three_d/props.py.
  lamp: { offset: [0, 3.35, 0.8], power: 420, color: null, always: false },
  campfire: { offset: [0, 0.75, 0], power: 140, color: "#ff9440", always: true },
  crystal: { offset: [0, 0.9, 0.2], power: 35, color: null, always: false },
};
const MAX_SET_LIGHTS = 6;
const MODEL_CACHE_SIZE = 40;

/** Fichiers GLB déjà lus, gardés d'une page à l'autre. */
const models = new Map<string, Promise<GLTF>>();

function loadModel(url: string): Promise<GLTF> {
  let model = models.get(url);
  if (model) models.delete(url); // remis en dernier : le plus récent
  else {
    model = new GLTFLoader().loadAsync(url);
    model.catch(() => models.delete(url));
  }
  models.set(url, model);
  if (models.size > MODEL_CACHE_SIZE) models.delete(models.keys().next().value!);
  return model;
}

const toThree = (x: number, y: number, z: number) => new THREE.Vector3(x, z, -y);

function mixHex(a: string, b: string, amount: number): string {
  const part = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16);
  return `#${[0, 1, 2].map((i) => Math.round(part(a, i) + (part(b, i) - part(a, i)) * amount).toString(16).padStart(2, "0")).join("")}`;
}

function eachMaterial(root: THREE.Object3D, action: (material: THREE.MeshStandardMaterial) => void) {
  root.traverse((node) => {
    if (!(node instanceof THREE.Mesh)) return;
    for (const material of Array.isArray(node.material) ? node.material : [node.material]) action(material as THREE.MeshStandardMaterial);
  });
}

/** Les matières indiquent de quelle couleur elles dépendent (voir `Tint` dans engine/three_d/mesh.py). */
function paint(root: THREE.Object3D, colors: Record<string, string>) {
  eachMaterial(root, (material) => {
    const { amina_field: field, amina_blend: blend, amina_amount: amount } = material.userData as Record<string, string | number>;
    const chosen = typeof field === "string" ? colors[field] : undefined;
    if (!chosen) return;
    const color = mixHex(chosen, String(blend ?? "#ffffff"), Number(amount ?? 0));
    material.color.set(color);
    if (material.emissive.getHex() !== 0) material.emissive.set(color);
  });
}

function cloneModel(gltf: GLTF): THREE.Object3D {
  const copy = cloneSkinned(gltf.scene);
  copy.traverse((node) => {
    if (!(node instanceof THREE.Mesh)) return;
    node.material = Array.isArray(node.material) ? node.material.map((m: THREE.Material) => m.clone()) : (node.material as THREE.Material).clone();
    node.castShadow = node.receiveShadow = true;
    node.frustumCulled = !(node instanceof THREE.SkinnedMesh); // un saut sort de la boîte englobante au repos
  });
  return copy;
}

const SKY_VERTEX = /* glsl */ `
  varying vec3 vDirection;
  void main() {
    vDirection = position;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }`;
const SKY_FRAGMENT = /* glsl */ `
  uniform vec3 low; uniform vec3 high; uniform float strength;
  varying vec3 vDirection;
  void main() {
    float t = clamp((normalize(vDirection).y - 0.02) / 0.60, 0.0, 1.0);
    gl_FragColor = vec4(mix(low, high, t) * strength, 1.0);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`;

export class SceneViewer {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly freeCamera = new THREE.PerspectiveCamera(40, 1, 0.05, 700);
  private readonly shotCamera = new THREE.PerspectiveCamera(38, 1, 0.05, 700);
  private readonly controls: OrbitControls;
  private readonly clock = new THREE.Timer();
  private readonly observer: ResizeObserver;

  private readonly sky: THREE.Mesh<THREE.SphereGeometry, THREE.ShaderMaterial>;
  private readonly stars: THREE.Points;
  private readonly sun = new THREE.DirectionalLight();
  private readonly fill = new THREE.DirectionalLight();
  private readonly setGroup = new THREE.Group();
  private readonly floor: THREE.Mesh;
  private readonly ring: THREE.Mesh;
  private readonly path = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: "#38bdf8" }));
  private readonly items = new Map<string, Loaded>();
  private reflections: THREE.WebGLRenderTarget | null = null;

  private data: ViewerScene | null = null;
  private environmentUrl: string | null | undefined = undefined;
  private lightingKey = "";
  private view: "free" | "shot" = "free";
  private playing = true;
  private time = 0;
  private selected: string | null = null;
  private dirty = true;
  private disposed = false;
  private frame = 0;
  private drag: { key: string; startX: number; startY: number; grab: THREE.Vector3; moved: boolean } | null = null;
  private pressed: { x: number; y: number } | null = null;
  private pending = 0;

  constructor(
    private readonly container: HTMLElement,
    private readonly events: () => ViewerEvents,
    private readonly onLoading: (busy: boolean) => void,
    private readonly onError: (message: string) => void,
  ) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    this.renderer.toneMapping = THREE.CustomToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.renderer.shadowMap.enabled = true;
    const canvas = this.renderer.domElement;
    canvas.className = "block size-full touch-none";
    container.appendChild(canvas);

    this.sky = new THREE.Mesh(
      new THREE.SphereGeometry(400, 32, 24),
      new THREE.ShaderMaterial({
        uniforms: { low: { value: new THREE.Color() }, high: { value: new THREE.Color() }, strength: { value: 1 } },
        vertexShader: SKY_VERTEX,
        fragmentShader: SKY_FRAGMENT,
        side: THREE.BackSide,
        depthWrite: false,
      }),
    );
    this.sky.renderOrder = -2;
    this.stars = new THREE.Points(
      starField(900),
      new THREE.PointsMaterial({ color: "#ffffff", size: 1.6, sizeAttenuation: false, fog: false, depthWrite: false, transparent: true, opacity: 0.85 }),
    );
    this.stars.renderOrder = -1;

    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    Object.assign(this.sun.shadow.camera, { left: -15, right: 15, top: 15, bottom: -15, near: 1, far: 90 });
    this.sun.shadow.normalBias = 0.03;

    // Sol simple de l'atelier de personnages, quand il n'y a pas de décor.
    this.floor = new THREE.Mesh(new THREE.CircleGeometry(60, 64), new THREE.MeshStandardMaterial({ color: "#7d80a8", roughness: 0.9 }));
    this.floor.rotation.x = -Math.PI / 2;
    this.floor.receiveShadow = true;
    this.ring = new THREE.Mesh(
      new THREE.RingGeometry(0.42, 0.5, 48),
      new THREE.MeshBasicMaterial({ color: "#a78bfa", transparent: true, opacity: 0.95, depthTest: false, fog: false, toneMapped: false }),
    );
    this.ring.rotation.x = -Math.PI / 2;
    this.ring.renderOrder = 5;
    this.ring.visible = false;
    this.path.renderOrder = 4;
    this.scene.add(this.sky, this.stars, this.sun, this.sun.target, this.fill, this.setGroup, this.floor, this.ring, this.path);

    this.freeCamera.position.set(1.4, 1.5, 4.2);
    this.controls = new OrbitControls(this.freeCamera, canvas);
    this.controls.target.set(0, 0.85, 0);
    this.controls.enableDamping = true;
    this.controls.minDistance = 0.6;
    this.controls.maxDistance = 45;
    this.controls.maxPolarAngle = Math.PI * 0.495;
    this.controls.addEventListener("change", this.invalidate);
    this.controls.update();

    // En phase de capture : un objet saisi ne doit pas aussi faire tourner la caméra.
    canvas.addEventListener("pointerdown", this.onPointerDown, { capture: true });
    canvas.addEventListener("pointermove", this.onPointerMove);
    canvas.addEventListener("pointerup", this.onPointerUp);
    canvas.addEventListener("pointercancel", this.onPointerUp);
    this.observer = new ResizeObserver(this.resize);
    this.observer.observe(container);
    this.resize();
    this.frame = requestAnimationFrame(this.loop);
  }

  // --- Commandes ------------------------------------------------------------------------------------

  setScene(data: ViewerScene) {
    this.data = data;
    this.applyLighting(data.lighting);
    if (data.environmentUrl !== undefined && data.environmentUrl !== this.environmentUrl) {
      this.environmentUrl = data.environmentUrl;
      void this.loadEnvironment(data.environmentUrl);
    }
    const keys = new Set(data.items.map((item) => item.key));
    for (const [key, loaded] of this.items) {
      if (!keys.has(key)) {
        this.discard(loaded);
        this.items.delete(key);
      }
    }
    for (const item of data.items) this.placeItem(item);
    this.path.geometry.setFromPoints((data.shot?.keys ?? []).map((key) => toThree(...key.position)));
    this.invalidate();
  }

  setView(view: "free" | "shot") {
    this.view = view;
    this.controls.enabled = view === "free";
    this.invalidate();
  }

  setPlaying(playing: boolean) {
    this.playing = playing;
    this.invalidate();
  }

  setTime(seconds: number) {
    this.time = seconds;
    this.invalidate();
  }

  select(key: string | null) {
    this.selected = key;
    this.invalidate();
  }

  /** Place la caméra libre pour bien voir un sujet de cette hauteur. */
  frameSubject(height: number, distance: number) {
    this.controls.target.set(0, height * 0.52, 0);
    this.freeCamera.position.set(distance * 0.32, height * 0.75, distance * 0.95);
    this.controls.update();
    this.invalidate();
  }

  /** Petite image de ce qui est affiché, sans les repères (sélection, trajet). */
  snapshot(width: number): string | null {
    if (this.pending > 0) return null;
    const source = this.renderer.domElement;
    const [ring, path] = [this.ring.visible, this.path.visible];
    this.ring.visible = this.path.visible = false;
    this.draw(false);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = Math.round((width * source.height) / source.width);
    canvas.getContext("2d")!.drawImage(source, 0, 0, canvas.width, canvas.height);
    [this.ring.visible, this.path.visible] = [ring, path];
    this.invalidate();
    return canvas.toDataURL("image/webp", 0.82);
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.frame);
    this.observer.disconnect();
    this.controls.dispose();
    for (const loaded of this.items.values()) this.discard(loaded);
    this.items.clear();
    this.scene.traverse((node) => {
      if (!(node instanceof THREE.Mesh || node instanceof THREE.Points || node instanceof THREE.Line)) return;
      (node.geometry as THREE.BufferGeometry).dispose();
      for (const material of Array.isArray(node.material) ? node.material : [node.material]) (material as THREE.Material).dispose();
    });
    this.reflections?.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
    this.renderer.domElement.remove();
  }

  // --- Contenu ----------------------------------------------------------------------------------------

  private async track<T>(work: Promise<T>): Promise<T | null> {
    this.pending += 1;
    this.onLoading(true);
    try {
      return await work;
    } catch (error) {
      if (!this.disposed) this.onError(error instanceof Error ? error.message : String(error));
      return null;
    } finally {
      this.pending -= 1;
      if (!this.disposed) {
        this.onLoading(this.pending > 0);
        this.invalidate();
      }
    }
  }

  private async loadEnvironment(url: string | null) {
    this.floor.visible = url === null;
    const gltf = url ? await this.track(loadModel(url)) : null;
    if (this.disposed || this.environmentUrl !== url || (url && !gltf)) return;
    this.setGroup.clear();
    if (!gltf) return;
    const set = gltf.scene.clone(true);
    const center = new THREE.Vector3();
    set.updateMatrixWorld(true);
    set.traverse((node) => {
      if (!(node instanceof THREE.Mesh)) return;
      const geometry = node.geometry as THREE.BufferGeometry;
      if (!geometry.boundingSphere) geometry.computeBoundingSphere();
      center.copy(geometry.boundingSphere!.center).applyMatrix4(node.matrixWorld);
      node.castShadow = center.length() < 32;
      node.receiveShadow = true;
      // Les astres sont au-delà de la brume, comme dans le rendu Blender.
      if (center.length() > 130) eachMaterial(node, (material) => (material.fog = false));
    });
    this.setGroup.add(set);
    this.applyGlow();
    this.warmUp();
  }

  private placeItem(item: ViewerItem) {
    let loaded = this.items.get(item.key);
    if (!loaded) {
      const grip = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial());
      grip.visible = false; // zone de saisie : jamais affichée, seulement visée par la souris
      loaded = { item, url: null, group: new THREE.Group(), model: null, grip, mixer: null, clips: [], current: null };
      loaded.group.add(grip);
      this.items.set(item.key, loaded);
      this.scene.add(loaded.group);
    }
    loaded.item = item;
    loaded.group.rotation.y = THREE.MathUtils.degToRad(item.rotation);
    loaded.group.scale.setScalar(item.scale);
    if (item.url && item.url !== loaded.url) {
      loaded.url = item.url;
      void this.loadItem(item.key, item.url);
    }
    if (loaded.model) {
      paint(loaded.model, item.colors);
      this.playClip(loaded);
    }
  }

  private async loadItem(key: string, url: string) {
    const gltf = await this.track(loadModel(url));
    const loaded = this.items.get(key);
    if (this.disposed || !gltf || !loaded || loaded.url !== url) return;
    if (loaded.model) this.removeModel(loaded);
    const model = cloneModel(gltf);
    loaded.model = model;
    loaded.clips = gltf.animations;
    loaded.mixer = gltf.animations.length > 0 ? new THREE.AnimationMixer(model) : null;
    loaded.current = null;
    loaded.group.add(model);
    paint(model, loaded.item.colors);
    this.playClip(loaded);
    const size = this.measure(model);
    loaded.grip.scale.set(Math.max(0.5, size.x), Math.max(0.3, size.y), Math.max(0.5, size.z));
    loaded.grip.position.set(0, loaded.grip.scale.y / 2, 0);
    this.applyGlow();
    this.warmUp();
  }

  private measure(model: THREE.Object3D): THREE.Vector3 {
    const size = new THREE.Vector3();
    model.traverse((node) => {
      if (!(node instanceof THREE.Mesh)) return;
      const geometry = node.geometry as THREE.BufferGeometry;
      if (!geometry.boundingBox) geometry.computeBoundingBox();
      size.max(geometry.boundingBox!.getSize(new THREE.Vector3()));
    });
    return size.min(new THREE.Vector3(6, 6, 6));
  }

  private playClip(loaded: Loaded) {
    const { mixer, item } = loaded;
    if (!mixer || !item.animation || loaded.current === item.animation) return;
    const clip = loaded.clips.find((candidate) => candidate.name === item.animation);
    if (!clip) return;
    mixer.stopAllAction();
    mixer.clipAction(clip).play();
    loaded.current = item.animation;
  }

  private removeModel(loaded: Loaded) {
    if (!loaded.model) return;
    loaded.mixer?.stopAllAction();
    // Les géométries appartiennent au cache : seules les matières copiées sont libérées.
    eachMaterial(loaded.model, (material) => material.dispose());
    loaded.group.remove(loaded.model);
    loaded.model = null;
  }

  private discard(loaded: Loaded) {
    this.removeModel(loaded);
    loaded.grip.geometry.dispose();
    this.scene.remove(loaded.group);
  }

  // --- Lumière ------------------------------------------------------------------------------------------

  private applyLighting(light: Lighting) {
    const key = JSON.stringify(light);
    if (key === this.lightingKey) return;
    this.lightingKey = key;
    const { low, high, strength } = this.sky.material.uniforms;
    low.value.set(light.sky_horizon);
    high.value.set(light.sky_top);
    strength.value = light.ambient;
    this.stars.visible = light.stars;

    const [elevation, azimuth] = [light.sun_elevation, light.sun_azimuth].map(THREE.MathUtils.degToRad);
    const direction = toThree(Math.sin(azimuth) * Math.cos(elevation), -Math.cos(azimuth) * Math.cos(elevation), Math.sin(elevation));
    this.sun.color.set(light.sun_color);
    this.sun.intensity = light.sun_energy;
    this.sun.position.copy(direction).multiplyScalar(45);
    this.sun.shadow.radius = 1 + light.sun_softness;
    this.fill.color.set(light.fill_color);
    this.fill.intensity = light.fill_energy;
    this.fill.position.copy(toThree(direction.x > 0 ? -0.45 : 0.45, -1, 0.35)).multiplyScalar(12);

    const fog = mixHex(light.sky_horizon, light.sky_top, 0.15);
    this.scene.fog = light.fog_amount > 0 ? new THREE.Fog(fog, FOG_START, FOG_START + FOG_DEPTH / light.fog_amount) : null;

    // Le ciel éclaire aussi la scène, comme dans Blender.
    const generator = new THREE.PMREMGenerator(this.renderer);
    const skyOnly = new THREE.Scene();
    const dome = this.sky.clone();
    skyOnly.add(dome);
    const target = generator.fromScene(skyOnly, 0, 0.1, 1000);
    generator.dispose();
    this.reflections?.dispose();
    this.reflections = target;
    this.scene.environment = target.texture;
    this.applyGlow();
  }

  /** Lampadaires, feux et cristaux éclairent vraiment la scène. */
  private applyGlow() {
    const dark = this.data?.lighting.lamps ?? false;
    const attach = (parent: THREE.Object3D, kind: string, color: string) => {
      const old = parent.getObjectByName("amina-glow");
      if (old) parent.remove(old);
      const glow = GLOW[kind];
      if (!glow || !(dark || glow.always)) return;
      const light = new THREE.PointLight(glow.color ?? color, glow.power / (4 * Math.PI), 0, 2);
      light.name = "amina-glow";
      light.position.set(...glow.offset);
      parent.add(light);
    };
    const lamps: THREE.Object3D[] = [];
    this.setGroup.traverse((node) => void (node.userData.amina_light && lamps.push(node)));
    const at = new THREE.Vector3();
    const distance = new Map(lamps.map((node) => [node, node.getWorldPosition(at).length()]));
    lamps.sort((a, b) => distance.get(a)! - distance.get(b)!);
    lamps.forEach((node, index) => attach(node, index < MAX_SET_LIGHTS ? String(node.userData.amina_light) : "", "#ffd9a0"));
    for (const { group, item } of this.items.values()) {
      if (item.kind) attach(group, item.kind, item.colors.color ?? "#ffffff");
    }
  }

  /** Prépare les programmes graphiques avant d'afficher, pour éviter un à-coup. */
  private warmUp() {
    this.renderer.compile(this.scene, this.camera);
    this.invalidate();
  }

  // --- Boucle d'affichage -----------------------------------------------------------------------------------

  private get camera(): THREE.PerspectiveCamera {
    return this.view === "shot" && this.data?.shot ? this.shotCamera : this.freeCamera;
  }

  private readonly invalidate = () => {
    this.dirty = true;
  };

  private readonly resize = () => {
    const { clientWidth: width, clientHeight: height } = this.container;
    if (width === 0 || height === 0) return;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(width, height, false);
    for (const camera of [this.freeCamera, this.shotCamera]) {
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    }
    this.draw();
  };

  private readonly loop = (now: number) => {
    if (this.disposed) return;
    this.frame = requestAnimationFrame(this.loop);
    this.clock.update(now);
    const delta = Math.min(this.clock.getDelta(), 0.1);
    if (this.playing && !this.drag) {
      const duration = this.data?.shot ? this.data.shot.frames / this.data.shot.fps : Infinity;
      this.time = this.time + delta >= duration ? 0 : this.time + delta;
      this.events().onTime?.(this.time);
      this.dirty = true;
    }
    if (this.view === "free") this.controls.update();
    if (this.dirty) this.draw();
  };

  private draw(markers = true) {
    this.dirty = false;
    const shot = this.data?.shot ?? null;
    const progress = shot ? Math.min(1, this.time / (shot.frames / shot.fps)) : 0;
    for (const loaded of this.items.values()) {
      const { item, group, mixer } = loaded;
      const facing = THREE.MathUtils.degToRad(item.rotation);
      const walked = (item.travel ?? 0) * progress;
      group.position.copy(toThree(item.x + Math.sin(facing) * walked, item.y - Math.cos(facing) * walked, item.z));
      mixer?.setTime(this.time);
    }
    if (shot) this.followShot(shot);
    const free = this.camera === this.freeCamera;
    const chosen = this.selected ? this.items.get(this.selected) : undefined;
    this.ring.visible = markers && free && chosen !== undefined;
    if (chosen) {
      this.ring.position.copy(chosen.group.position).setY(chosen.group.position.y + 0.02);
      this.ring.scale.setScalar(Math.max(1, Math.max(chosen.grip.scale.x, chosen.grip.scale.z) * 1.1 * chosen.item.scale));
    }
    this.path.visible = markers && free && (shot?.keys.length ?? 0) > 1;
    this.sky.position.copy(this.camera.position);
    this.stars.position.copy(this.camera.position);
    this.renderer.render(this.scene, this.camera);
  }

  private followShot({ keys, fps }: { keys: CameraKey[]; fps: number }) {
    const frame = this.time * fps;
    const next = Math.max(1, keys.findIndex((key) => key.frame >= frame));
    const [a, b] = [keys[next - 1] ?? keys[0], keys[next] ?? keys[keys.length - 1]];
    const t = b.frame > a.frame ? THREE.MathUtils.clamp((frame - a.frame) / (b.frame - a.frame), 0, 1) : 0;
    this.shotCamera.position.copy(toThree(...a.position).lerp(toThree(...b.position), t));
    this.shotCamera.lookAt(toThree(...a.target).lerp(toThree(...b.target), t));
    this.shotCamera.fov = a.fov + (b.fov - a.fov) * t;
    this.shotCamera.updateProjectionMatrix();
  }

  // --- Souris : sélectionner et déplacer -------------------------------------------------------------------------

  private ray(event: PointerEvent): THREE.Raycaster {
    const box = this.renderer.domElement.getBoundingClientRect();
    const point = new THREE.Vector2(((event.clientX - box.left) / box.width) * 2 - 1, 1 - ((event.clientY - box.top) / box.height) * 2);
    const caster = new THREE.Raycaster();
    caster.setFromCamera(point, this.freeCamera);
    return caster;
  }

  private groundPoint(event: PointerEvent): THREE.Vector3 | null {
    return this.ray(event).ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
  }

  private readonly onPointerDown = (event: PointerEvent) => {
    if (this.view !== "free" || event.button !== 0 || !this.events().onSelect) return;
    this.pressed = { x: event.clientX, y: event.clientY };
    const grips = [...this.items.values()].map((loaded) => loaded.grip);
    const hit = this.ray(event).intersectObjects(grips, false)[0];
    const found = hit && [...this.items.values()].find((loaded) => loaded.grip === hit.object);
    const grab = this.groundPoint(event);
    if (!found || !grab) return;
    event.stopImmediatePropagation();
    this.renderer.domElement.setPointerCapture(event.pointerId);
    this.drag = { key: found.item.key, startX: found.item.x, startY: found.item.y, grab, moved: false };
    this.events().onSelect?.(found.item.key);
  };

  private readonly onPointerMove = (event: PointerEvent) => {
    if (!this.drag || !this.pressed) return;
    if (!this.drag.moved && Math.hypot(event.clientX - this.pressed.x, event.clientY - this.pressed.y) < 4) return;
    const point = this.groundPoint(event);
    if (!point) return;
    this.drag.moved = true;
    this.events().onMove?.(this.drag.key, this.drag.startX + point.x - this.drag.grab.x, this.drag.startY - (point.z - this.drag.grab.z));
  };

  private readonly onPointerUp = (event: PointerEvent) => {
    const { drag, pressed } = this;
    this.drag = this.pressed = null;
    // Un simple clic dans le vide retire la sélection ; un glissement tourne la caméra.
    if (!drag && pressed && Math.hypot(event.clientX - pressed.x, event.clientY - pressed.y) < 4) this.events().onSelect?.(null);
  };
}

function starField(count: number): THREE.BufferGeometry {
  const points: THREE.Vector3[] = [];
  for (let i = 0; i < count; i += 1) {
    // Suite de Fibonacci bousculée : réparties sur le ciel, toujours les mêmes.
    const y = 0.02 + 0.98 * ((i * 0.754877666) % 1);
    const angle = i * 2.399963 + Math.sin(i * 12.9898) * 3;
    const radius = Math.sqrt(1 - y * y);
    points.push(new THREE.Vector3(Math.cos(angle) * radius, y, Math.sin(angle) * radius).multiplyScalar(380));
  }
  return new THREE.BufferGeometry().setFromPoints(points);
}
