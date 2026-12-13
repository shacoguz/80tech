// MapLibre GL JS için sıfır bağımlılıklı prosedürel mimari cephe ve çatı dokuları (128x128)
function createCanvasTexture(size, drawFn) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  drawFn(ctx, size);
  const imgData = ctx.getImageData(0, 0, size, size);
  return {
    width: size,
    height: size,
    data: imgData.data,
  };
}

// 1. Müstakil / Az Katlı Konut Cephesi (Sıcak sıva, ahşap pervazlı pencereler, kat silmesi)
function buildHouseFacade(isNight) {
  return createCanvasTexture(128, (ctx, s) => {
    ctx.fillStyle = isNight ? '#1e2433' : '#efe3d3';
    ctx.fillRect(0, 0, s, s);

    // Sıva mikro dokusu
    for (let y = 0; y < s; y += 4) {
      for (let x = 0; x < s; x += 4) {
        if ((x + y) % 8 === 0) {
          ctx.fillStyle = isNight ? 'rgba(255,255,255,0.02)' : 'rgba(120,90,60,0.05)';
          ctx.fillRect(x, y, 2, 2);
        }
      }
    }

    // Kat arası taş silme çizgileri
    ctx.fillStyle = isNight ? '#0f172a' : '#cbb89d';
    ctx.fillRect(0, 0, s, 4);
    ctx.fillRect(0, 64, s, 4);

    // 2x2 Pencere ızgarası
    const cols = [16, 76];
    const rows = [14, 78];
    rows.forEach((wy, rIdx) => {
      cols.forEach((wx, cIdx) => {
        // Ahşap / taş çerçeve
        ctx.fillStyle = isNight ? '#090d16' : '#78350f';
        ctx.fillRect(wx - 3, wy - 3, 42, 44);

        // Cam yüzeyi (Gece seçili pencerelerde sıcak ev ışığı)
        const isLit = isNight && (rIdx + cIdx) % 2 === 0;
        if (isLit) {
          ctx.fillStyle = '#fbbf24';
          ctx.fillRect(wx, wy, 36, 38);
          ctx.fillStyle = 'rgba(254, 249, 195, 0.65)';
          ctx.fillRect(wx + 3, wy + 3, 14, 15);
        } else {
          ctx.fillStyle = isNight ? '#0b1120' : '#1e3a5f';
          ctx.fillRect(wx, wy, 36, 38);
          // Gökyüzü diyagonal yansıması
          ctx.fillStyle = isNight ? 'rgba(56, 189, 248, 0.08)' : 'rgba(186, 230, 253, 0.45)';
          ctx.beginPath();
          ctx.moveTo(wx, wy);
          ctx.lineTo(wx + 22, wy);
          ctx.lineTo(wx, wy + 24);
          ctx.closePath();
          ctx.fill();
        }

        // Pencere orta kayıtları (4 bölmeli doğrama)
        ctx.fillStyle = isNight ? '#1e293b' : '#f8fafc';
        ctx.fillRect(wx + 17, wy, 2, 38);
        ctx.fillRect(wx, wy + 18, 36, 2);

        // Alt denizlik (pervaz)
        ctx.fillStyle = isNight ? '#334155' : '#d6c7b2';
        ctx.fillRect(wx - 4, wy + 38, 44, 4);
      });
    });
  });
}

// 2. Orta Katlı Apartman Cephesi (Limestone beton paneller, balkon gölgeleri, geniş pencereler)
function buildApartmentFacade(isNight) {
  return createCanvasTexture(128, (ctx, s) => {
    ctx.fillStyle = isNight ? '#172033' : '#dce3ec';
    ctx.fillRect(0, 0, s, s);

    // Dikey kolon derzleri
    ctx.fillStyle = isNight ? '#0f172a' : '#b8c4d4';
    ctx.fillRect(0, 0, 4, s);
    ctx.fillRect(62, 0, 4, s);

    // 4 katlı sık pencere ve balkon bandı
    for (let row = 0; row < 4; row++) {
      const y = row * 32;
      // Balkon döşeme hattı ve alt gölgesi
      ctx.fillStyle = isNight ? '#090e1a' : '#94a3b8';
      ctx.fillRect(0, y, s, 4);
      ctx.fillStyle = isNight ? 'rgba(0,0,0,0.45)' : 'rgba(15,23,42,0.14)';
      ctx.fillRect(0, y + 4, s, 4);

      [10, 72].forEach((wx, cIdx) => {
        // Pencere kasası
        ctx.fillStyle = isNight ? '#090d16' : '#334155';
        ctx.fillRect(wx - 2, y + 7, 46, 21);

        const litPattern = (row * 3 + cIdx) % 3;
        if (isNight && litPattern === 0) {
          ctx.fillStyle = '#f59e0b';
        } else if (isNight && litPattern === 1) {
          ctx.fillStyle = '#fde68a';
        } else if (isNight) {
          ctx.fillStyle = '#0c1426';
        } else {
          ctx.fillStyle = '#2563eb';
        }
        ctx.fillRect(wx, y + 9, 42, 17);

        // Cam yansıması
        if (!isNight) {
          ctx.fillStyle = 'rgba(224, 242, 254, 0.52)';
          ctx.fillRect(wx + 2, y + 10, 12, 15);
          ctx.fillRect(wx + 24, y + 10, 8, 15);
        }

        // Doğrama dikmeleri
        ctx.fillStyle = isNight ? '#1e293b' : '#cbd5e1';
        ctx.fillRect(wx + 14, y + 9, 2, 17);
        ctx.fillRect(wx + 28, y + 9, 2, 17);
      });
    }
  });
}

// 3. Modern Yüksek Bina & Cam Giydirme Cephe (Curtain Wall)
function buildTowerFacade(isNight) {
  return createCanvasTexture(128, (ctx, s) => {
    // Alüminyum strüktür zemini
    ctx.fillStyle = isNight ? '#090d16' : '#1e293b';
    ctx.fillRect(0, 0, s, s);

    const cellW = 16;
    const cellH = 32;
    for (let r = 0; r < 4; r++) {
      for (let c = 0; c < 8; c++) {
        const x = c * cellW + 1;
        const y = r * cellH + 2;

        if (isNight) {
          const mode = (r * 7 + c * 3) % 5;
          if (mode === 0 || mode === 1) {
            ctx.fillStyle = '#38bdf8'; // Soğuk ofis ışığı
          } else if (mode === 2) {
            ctx.fillStyle = '#fbbf24'; // Sıcak iç mekan ışığı
          } else {
            ctx.fillStyle = '#0f172a'; // Karanlık cam
          }
        } else {
          ctx.fillStyle = (r + c) % 2 === 0 ? '#0284c7' : '#0369a1';
        }
        ctx.fillRect(x, y, cellW - 2, cellH - 6);

        // Gündüz gökyüzü yansıma şeridi
        if (!isNight) {
          ctx.fillStyle = 'rgba(224, 242, 254, 0.42)';
          ctx.fillRect(x + 2, y + 2, 4, cellH - 10);
        }

        // Kat arası metal spandrel bandı
        ctx.fillStyle = isNight ? '#1e293b' : '#475569';
        ctx.fillRect(x, y + cellH - 6, cellW - 2, 4);
      }
    }
  });
}

// 4. Zemin Kat Ticari Vitrin & Kolon Bandı
function buildStorefrontTexture(isNight) {
  return createCanvasTexture(128, (ctx, s) => {
    ctx.fillStyle = isNight ? '#111827' : '#475569';
    ctx.fillRect(0, 0, s, s);

    // Taş kolonlar
    ctx.fillStyle = isNight ? '#1f2937' : '#cbd5e1';
    ctx.fillRect(0, 0, 12, s);
    ctx.fillRect(60, 0, 12, s);
    ctx.fillRect(116, 0, 12, s);

    // Geniş vitrin camları
    [14, 74].forEach((vx) => {
      ctx.fillStyle = isNight ? '#fef08a' : '#0ea5e9';
      ctx.fillRect(vx, 18, 40, 96);

      // Tente / saçak gölgesi
      ctx.fillStyle = isNight ? '#065f46' : '#0f766e';
      ctx.fillRect(vx - 2, 10, 44, 12);

      if (!isNight) {
        ctx.fillStyle = 'rgba(255,255,255,0.45)';
        ctx.fillRect(vx + 4, 24, 10, 84);
      }
    });
  });
}

// 5. Geleneksel Oluklu Kiremit Çatı Dokusu (Karabük & Safranbolu Evleri)
function buildTerracottaRoofTexture() {
  return createCanvasTexture(128, (ctx, s) => {
    ctx.fillStyle = '#9a3412';
    ctx.fillRect(0, 0, s, s);

    // Yatay kiremit sıraları
    for (let y = 0; y < s; y += 16) {
      ctx.fillStyle = '#7c2d12';
      ctx.fillRect(0, y + 13, s, 3);
      ctx.fillStyle = 'rgba(251, 146, 60, 0.28)';
      ctx.fillRect(0, y + 1, s, 3);

      // Dikey kiremit olukları
      const offset = (y / 16) % 2 === 0 ? 0 : 8;
      for (let x = offset; x < s; x += 16) {
        ctx.fillStyle = '#431407';
        ctx.fillRect(x, y, 2, 16);
        ctx.fillStyle = '#c2410c';
        ctx.fillRect(x + 3, y + 2, 9, 11);
      }
    }
  });
}

// 6. Modern Kenetli Arduvaz / Teras Çatı Dokusu
function buildSlateRoofTexture() {
  return createCanvasTexture(128, (ctx, s) => {
    ctx.fillStyle = '#334155';
    ctx.fillRect(0, 0, s, s);

    // Metal kenet çizgileri
    for (let x = 0; x < s; x += 16) {
      ctx.fillStyle = '#1e293b';
      ctx.fillRect(x, 0, 2, s);
      ctx.fillStyle = 'rgba(148, 163, 184, 0.22)';
      ctx.fillRect(x + 2, 0, 2, s);
    }

    // Çatı çakıl / yalıtım dokusu
    for (let y = 4; y < s; y += 8) {
      for (let x = 4; x < s; x += 8) {
        ctx.fillStyle = (x + y) % 16 === 0 ? 'rgba(15,23,42,0.35)' : 'rgba(203,213,225,0.12)';
        ctx.fillRect(x, y, 2, 2);
      }
    }
  });
}

export function registerBuildingTextures(map) {
  const textures = {
    'facade-house-day': buildHouseFacade(false),
    'facade-house-night': buildHouseFacade(true),
    'facade-apt-day': buildApartmentFacade(false),
    'facade-apt-night': buildApartmentFacade(true),
    'facade-tower-day': buildTowerFacade(false),
    'facade-tower-night': buildTowerFacade(true),
    'storefront-day': buildStorefrontTexture(false),
    'storefront-night': buildStorefrontTexture(true),
    'roof-terracotta': buildTerracottaRoofTexture(),
    'roof-slate': buildSlateRoofTexture(),
  };

  Object.entries(textures).forEach(([id, image]) => {
    if (!map.hasImage(id)) {
      map.addImage(id, image);
    }
  });
}