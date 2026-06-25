import React, { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js'
import './ModelViewer.css'

export default function ModelViewer({ stlBlob, meshStats }) {
  const mountRef = useRef(null)
  const sceneRef = useRef({})
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!stlBlob || !mountRef.current) return

    const el = mountRef.current
    const W  = el.clientWidth
    const H  = el.clientHeight

    // ── Scene ──────────────────────────────────────────────────────────────
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    renderer.setSize(W, H)
    renderer.setPixelRatio(window.devicePixelRatio)
    renderer.shadowMap.enabled = true
    el.appendChild(renderer.domElement)

    const scene  = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(45, W / H, 0.1, 2000)
    camera.position.set(0, 0, 200)

    // ── Lighting ───────────────────────────────────────────────────────────
    const ambient = new THREE.AmbientLight(0x223344, 2.0)
    scene.add(ambient)

    const dirLight = new THREE.DirectionalLight(0x00c8ff, 2.5)
    dirLight.position.set(100, 200, 100)
    dirLight.castShadow = true
    scene.add(dirLight)

    const rimLight = new THREE.DirectionalLight(0xffad2e, 0.8)
    rimLight.position.set(-100, -50, -100)
    scene.add(rimLight)

    // ── Grid helper ────────────────────────────────────────────────────────
    const grid = new THREE.GridHelper(300, 30, 0x0a1a2e, 0x0a1a2e)
    grid.position.y = -80
    scene.add(grid)

    // ── OrbitControls ──────────────────────────────────────────────────────
    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping     = true
    controls.dampingFactor     = 0.08
    controls.autoRotate        = true
    controls.autoRotateSpeed   = 1.5
    controls.enablePan         = true
    controls.minDistance       = 20
    controls.maxDistance       = 800

    // ── Load STL from Blob ─────────────────────────────────────────────────
    const url    = URL.createObjectURL(stlBlob)
    const loader = new STLLoader()

    loader.load(url, (geometry) => {
      geometry.computeVertexNormals()
      geometry.center()

      // Fit camera to model
      geometry.computeBoundingBox()
      const box  = geometry.boundingBox
      const size = new THREE.Vector3()
      box.getSize(size)
      const maxDim = Math.max(size.x, size.y, size.z)
      camera.position.set(0, 0, maxDim * 2.0)
      controls.update()

      const material = new THREE.MeshPhongMaterial({
        color     : 0xc8e8ff,
        specular  : 0x88ccff,
        shininess : 60,
        transparent: true,
        opacity   : 0.92,
        side      : THREE.DoubleSide,
      })

      const mesh = new THREE.Mesh(geometry, material)
      mesh.castShadow    = true
      mesh.receiveShadow = true
      scene.add(mesh)

      // Wireframe overlay (subtle)
      const wireMat = new THREE.MeshBasicMaterial({
        color      : 0x00c8ff,
        wireframe  : true,
        transparent: true,
        opacity    : 0.06,
      })
      scene.add(new THREE.Mesh(geometry, wireMat))

      URL.revokeObjectURL(url)
      setLoading(false)
    })

    // ── Animate ────────────────────────────────────────────────────────────
    let animId
    const animate = () => {
      animId = requestAnimationFrame(animate)
      controls.update()
      renderer.render(scene, camera)
    }
    animate()

    // ── Resize handler ─────────────────────────────────────────────────────
    const onResize = () => {
      const nW = el.clientWidth
      const nH = el.clientHeight
      camera.aspect = nW / nH
      camera.updateProjectionMatrix()
      renderer.setSize(nW, nH)
    }
    window.addEventListener('resize', onResize)

    sceneRef.current = { renderer, controls, animId }

    return () => {
      cancelAnimationFrame(animId)
      controls.dispose()
      renderer.dispose()
      window.removeEventListener('resize', onResize)
      if (el.contains(renderer.domElement)) el.removeChild(renderer.domElement)
    }
  }, [stlBlob])

  return (
    <div className="card viewer-card">
      <div className="card-title">④ 3D Preview</div>
      <div className="viewer-mount" ref={mountRef}>
        {loading && (
          <div className="viewer-loading mono">
            <div className="spinner">⬡</div>
            Loading mesh…
          </div>
        )}
      </div>
      <p className="viewer-hint mono">Drag to orbit · Scroll to zoom · Right-drag to pan</p>
    </div>
  )
}
