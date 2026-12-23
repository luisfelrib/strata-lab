import * as THREE from 'three';

/* ============================================================================
 * Procedural texture helpers shared by the game (plan: "Contrato compartilhado").
 * Ball textures live here; table/floor/glow textures stay in game.js.
 * ==========================================================================*/

// Builds a THREE.CanvasTexture from a canvas painted by `draw`.
// smooth=true  -> LinearFilter + mipmaps (balls/text: no aliasing when scaled)
// smooth=false -> NearestFilter (crisp pixel-art look)
export function canvasTexture(w, h, draw, smooth = false) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  if (smooth) {
    t.magFilter = THREE.LinearFilter;
    t.minFilter = THREE.LinearMipmapLinearFilter;
  } else {
    t.magFilter = THREE.NearestFilter;
    t.minFilter = THREE.NearestFilter;
  }
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// 3x5 pixel font for ball numbers (keeps the retro identity, crisp at any size).
export const DIGIT_FONT = {
  0: [7, 5, 5, 5, 7], 1: [2, 6, 2, 2, 7], 2: [7, 1, 7, 4, 7], 3: [7, 1, 7, 1, 7],
  4: [5, 5, 7, 1, 1], 5: [7, 4, 7, 1, 7], 6: [7, 4, 7, 5, 7], 7: [7, 1, 2, 2, 2],
  8: [7, 5, 7, 5, 7], 9: [7, 5, 7, 1, 7],
};

export function drawPixelDigits(g, str, cx, cy, cell, color) {
  const wpx = str.length * 4 * cell - cell;
  const x0 = cx - wpx / 2, y0 = cy - (5 * cell) / 2;
  g.fillStyle = color;
  for (let i = 0; i < str.length; i++) {
    const rows = DIGIT_FONT[str[i]];
    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 3; c++) {
        if (rows[r] & (4 >> c)) {
          g.fillRect(
            Math.round(x0 + i * 4 * cell + c * cell),
            Math.round(y0 + r * cell),
            cell, cell
          );
        }
      }
    }
  }
}

// More saturated / vivid ball palette (plan: "palette mais saturada").
const BALL_COLORS = {
  // calibrated to stay vivid through the CRT scanlines/vignette (they darken the scene)
  1: '#ffdd1f', 2: '#2e73ff', 3: '#ff3d47', 4: '#aa43ff', 5: '#ff9227',
  6: '#1ed05f', 7: '#b94539', 8: '#1d1d28',
  9: '#ffdd1f', 10: '#2e73ff', 11: '#ff3d47', 12: '#aa43ff', 13: '#ff9227',
  14: '#1ed05f', 15: '#b94539',
};

// Paints one ball body (solid / stripe / white) + fake-3D shading.
// When `withNumber`, overlays the white circle + pixel number last (max contrast).
function drawBall(g, s, n, withNumber) {
  if (n === 0) {
    g.fillStyle = '#f4f4ec'; g.fillRect(0, 0, s, s);
  } else if (n > 8) {
    g.fillStyle = '#f6f6ee'; g.fillRect(0, 0, s, s);
    g.fillStyle = BALL_COLORS[n]; g.fillRect(0, s * 0.22, s, s * 0.56);
    const edge = Math.max(2, s * 0.012);
    g.fillStyle = 'rgba(0,0,0,.20)';
    g.fillRect(0, s * 0.22, s, edge);
    g.fillRect(0, s * 0.78 - edge, s, edge);
  } else {
    g.fillStyle = BALL_COLORS[n]; g.fillRect(0, 0, s, s);
  }

  // fake 3D: top-left highlight + edge darkening (before the number, so it
  // doesn't wash out contrast)
  let gr = g.createRadialGradient(s * 0.30, s * 0.26, 2, s * 0.30, s * 0.26, s * 0.5);
  gr.addColorStop(0, 'rgba(255,255,255,.34)');
  gr.addColorStop(0.4, 'rgba(255,255,255,.08)');
  gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, s, s);
  gr = g.createRadialGradient(s / 2, s / 2, s * 0.34, s / 2, s / 2, s * 0.52);
  gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(1, 'rgba(0,0,0,.38)');
  g.fillStyle = gr; g.fillRect(0, 0, s, s);
  g.fillStyle = 'rgba(255,255,255,.9)';
  g.beginPath(); g.ellipse(s * 0.31, s * 0.24, s * 0.055, s * 0.04, -0.6, 0, 7); g.fill();

  // circle + number last: maximum contrast, nothing drawn on top
  if (withNumber && n > 0) {
    g.fillStyle = '#f8f8f2';
    g.beginPath(); g.arc(s / 2, s / 2, s * 0.35, 0, 7); g.fill();
    g.strokeStyle = 'rgba(0,0,0,.35)'; g.lineWidth = Math.max(2, s * 0.012);
    g.beginPath(); g.arc(s / 2, s / 2, s * 0.35, 0, 7); g.stroke();
    drawPixelDigits(g, String(n), s / 2, s / 2 + s * 0.01, s * 0.11, '#000');
  }
}

// Returns { numbered, plain } 256px textures for ball `n`.
// plain = same color/stripe, no circle and no number (used while balls roll).
export function makeBallTextures(n) {
  const S = 256;
  return {
    numbered: canvasTexture(S, S, (g) => drawBall(g, S, n, true), true),
    plain: canvasTexture(S, S, (g) => drawBall(g, S, n, false), true),
  };
}

// 64x8: white dash on transparent, RepeatWrapping on X. Used by the aim strip
// (replaces the old 1px LineDashedMaterial for a crisp, texture-based dash).
export function dashTexture() {
  const t = canvasTexture(64, 8, (g, w, h) => {
    g.clearRect(0, 0, w, h);
    g.fillStyle = '#ffffff';
    // dash ~59% of the tile, gap the rest (same rhythm as old dashSize/gapSize)
    g.fillRect(0, 0, Math.round(w * 0.59), h);
  }, true);
  t.wrapS = THREE.RepeatWrapping;
  t.wrapT = THREE.ClampToEdgeWrapping;
  return t;
}

// Cue wood: 256x512, lengthwise grain + figure + varnish + sheen.
// Canvas top = shaft tip (dark), bottom = butt (glossy). Smooth-filtered.
export function woodTexture() {
  return canvasTexture(256, 512, (g, w, h) => {
    // base + lengthwise grain streaks (vary along x = around the shaft)
    g.fillStyle = '#2a1c10'; g.fillRect(0, 0, w, h);
    for (let x = 0; x < w; x++) {
      const n =
        Math.sin(x * 0.11) * 0.5 +
        Math.sin(x * 0.31 + 1.7) * 0.3 +
        Math.sin(x * 0.73 + 4.1) * 0.2 +
        Math.random() * 0.15;
      const l = 16 + n * 10;
      g.fillStyle = 'rgb(' + ((40 + l) | 0) + ',' + ((27 + l * 0.7) | 0) + ',' + ((16 + l * 0.45) | 0) + ')';
      g.fillRect(x, 0, 1, h);
    }
    // a few darker wavy grain lines for figure
    for (let i = 0; i < 10; i++) {
      const x0 = Math.random() * w;
      g.strokeStyle = 'rgba(0,0,0,.22)';
      g.lineWidth = 1 + Math.random() * 1.5;
      g.beginPath();
      g.moveTo(x0, 0);
      for (let y = 0; y <= h; y += 32) g.lineTo(x0 + Math.sin(y * 0.02 + i) * 3, y);
      g.stroke();
    }
    // tip (dark, canvas top) -> butt (glossy, canvas bottom)
    const gr = g.createLinearGradient(0, 0, 0, h);
    gr.addColorStop(0, 'rgba(0,0,0,.45)');
    gr.addColorStop(0.35, 'rgba(0,0,0,0)');
    gr.addColorStop(0.8, 'rgba(255,214,140,.10)');
    gr.addColorStop(1, 'rgba(255,224,160,.18)');
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
    // varnish: soft axial specular stripe (highlight along the shaft)
    const sheen = g.createLinearGradient(0, 0, w, 0);
    sheen.addColorStop(0.30, 'rgba(255,255,255,0)');
    sheen.addColorStop(0.42, 'rgba(255,240,200,.10)');
    sheen.addColorStop(0.50, 'rgba(255,255,255,.16)');
    sheen.addColorStop(0.58, 'rgba(255,240,200,.10)');
    sheen.addColorStop(0.70, 'rgba(255,255,255,0)');
    g.fillStyle = sheen; g.fillRect(0, 0, w, h);
  }, true);
}
