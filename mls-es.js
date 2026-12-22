// Spanish for the MLS's own words, used by the Spanish home pages (/es/buscar-casas/ and /es/casas/...).
//  1. WORDS: the MLS's fixed values ("Central Natural Gas") in Spanish. Anything not in the list stays in English.
//     tools/build_listing_pages.py reads the same list and prints any MLS value that is missing from it.
//  2. The "Ver en español" button: an automatic translation of the listing agent's description, made by the
//     listings Worker (/es/<mlsId>). The original English is shown first and is always one tap away.
(function () {
  var WORDS = /*WORDS*/{
    "single family": "Casa unifamiliar", "single family residence": "Casa unifamiliar", "residential": "Residencial", "townhouse": "Casa adosada", "townhome": "Casa adosada", "twin home": "Casa gemela", "twinhome": "Casa gemela", "condominium": "Condominio", "condo": "Condominio", "duplex": "Dúplex", "triplex": "Tríplex", "fourplex": "Cuádruplex", "multi family": "Multifamiliar", "multi-family": "Multifamiliar", "multifamily": "Multifamiliar", "apartment": "Apartamento", "manufactured home": "Casa prefabricada", "manufactured": "Prefabricada", "mobile home": "Casa móvil", "modular": "Modular", "modular home": "Casa modular", "land": "Terreno", "lot": "Terreno", "lots and land": "Terreno", "residential lot": "Terreno residencial", "acreage": "Casa con terreno grande", "farm": "Granja", "commercial": "Comercial",
    "ranch": "De un piso (ranch)", "two story": "Dos pisos", "2 story": "Dos pisos", "one and half story": "Piso y medio", "one and a half story": "Piso y medio", "1 1/2 story": "Piso y medio", "1.5 story": "Piso y medio", "three story": "Tres pisos", "3 story": "Tres pisos", "split foyer": "Entrada a medio nivel (split foyer)", "multi level": "Varios niveles", "multi-level": "Varios niveles", "split level": "Niveles divididos", "3 level": "Tres niveles", "4 level": "Cuatro niveles", "bungalow": "Bungalow", "other": "Otro", "none": "Ninguno", "yes": "Sí", "no": "No",
    "central natural gas": "Calefacción central de gas natural", "natural gas": "Gas natural", "central electric": "Calefacción central eléctrica", "electric": "Eléctrica", "central propane": "Calefacción central de propano", "propane": "Propano", "electric baseboard": "Calefacción eléctrica de zócalo", "baseboard": "Calefacción de zócalo", "hot water": "Agua caliente", "hot water/steam": "Agua caliente / vapor", "steam": "Vapor", "radiant": "Calefacción radiante", "in floor heat": "Piso con calefacción", "in-floor heat": "Piso con calefacción", "radiant floor": "Piso con calefacción", "heat pump": "Bomba de calor", "geothermal": "Geotérmica", "wood": "Madera", "wall unit": "Unidad de pared", "space heater": "Calentador de ambiente", "90% efficient": "90% de eficiencia", "forced air": "Aire forzado", "two or more units": "Dos o más unidades",
    "one central air unit": "Aire acondicionado central", "central air": "Aire acondicionado central", "two or more central air units": "Dos o más unidades de aire acondicionado central", "2+ central air units": "Dos o más unidades de aire acondicionado central", "window unit": "Unidad de ventana", "window units": "Unidades de ventana", "ductless": "Aire acondicionado sin ductos", "mini split": "Aire acondicionado mini split",
    "poured": "Concreto colado", "poured concrete": "Concreto colado", "block": "Bloque", "slab": "Losa de concreto", "slab on grade": "Losa de concreto a nivel del suelo", "stone": "Piedra", "brick": "Ladrillo", "crawl space": "Espacio bajo el piso", "pier": "Pilares", "wood foundation": "Madera",
    "carpet": "Alfombra", "laminate": "Laminado", "vinyl": "Vinilo", "tile": "Azulejo", "ceramic": "Cerámica", "ceramic tile": "Azulejo de cerámica", "hardwood": "Madera", "concrete": "Concreto", "linoleum": "Linóleo", "luxury vinyl": "Vinilo de lujo",
    "composition": "Tejas de composición", "asphalt": "Asfalto", "asphalt shingle": "Tejas de asfalto", "shingle": "Tejas", "shingle composition": "Tejas de composición", "metal": "Metal", "steel": "Acero", "flat": "Plano", "rubber": "Goma", "hard board": "Tablero duro", "hardboard": "Tablero duro", "cement siding": "Fibrocemento", "cement board": "Fibrocemento", "part brick": "Ladrillo en parte", "part stone": "Piedra en parte", "stucco": "Estuco", "aluminum": "Aluminio", "cedar": "Cedro", "log": "Troncos",
    "master bed main level": "Recámara principal en planta baja", "primary bed main level": "Recámara principal en planta baja", "3+ bedrooms same level": "3 o más recámaras en el mismo nivel", "master bath": "Baño en la recámara principal", "primary bath": "Baño en la recámara principal", "formal dining rm": "Comedor formal", "formal dining room": "Comedor formal", "vaulted ceiling": "Techo alto", "vaulted ceilings": "Techos altos", "tray ceiling": "Techo en bandeja", "9 ft+ ceiling in lwr lvl": "Techo de 9 pies o más en el nivel inferior", "main floor laundry": "Lavandería en planta baja", "wet bar": "Bar con lavabo", "sun room": "Solario", "sunroom": "Solario", "four season room": "Cuarto para las cuatro estaciones", "skylight": "Tragaluz", "skylights": "Tragaluces", "ceiling fan": "Ventilador de techo", "ceiling fans": "Ventiladores de techo", "security system": "Sistema de seguridad", "hot tub": "Jacuzzi", "sauna": "Sauna", "central vacuum": "Aspiradora central", "walk-in closet": "Clóset grande", "main level": "Planta baja", "lower level": "Nivel inferior", "upper level": "Nivel superior",
    "landscaping": "Jardín arreglado", "partial fence": "Cerca parcial", "privacy fence": "Cerca de privacidad", "wood fence": "Cerca de madera", "fence - other": "Otro tipo de cerca", "chain link": "Cerca de malla", "deck": "Terraza (deck)", "covered deck": "Terraza cubierta", "patio": "Patio", "covered patio": "Patio cubierto", "porch": "Porche", "front porch": "Porche al frente", "screened porch": "Porche con malla", "concrete drive": "Entrada de concreto", "asphalt drive": "Entrada de asfalto", "gravel drive": "Entrada de grava", "shade trees": "Árboles de sombra", "lawn sprinkler ungrd": "Riego automático subterráneo", "cable tv": "TV por cable", "additional buildings": "Otras construcciones", "storage shed": "Cobertizo", "shed": "Cobertizo", "outbuilding": "Construcción aparte", "outbuildings": "Construcciones aparte", "pole barn": "Bodega (pole barn)", "barn": "Granero", "pool": "Alberca", "windbreak": "Barrera de árboles contra el viento",
    "corner": "Esquina", "corner lot": "Terreno de esquina", "cul-de-sac": "Calle cerrada", "city lot": "Terreno en la ciudad", "city": "Ciudad", "irregular": "Irregular", "rectangular": "Rectangular", "level": "Plano", "sloped": "Con pendiente", "walk-out": "Sótano con salida", "walk-out lot": "Terreno con salida del sótano", "walkout": "Sótano con salida", "garden": "Jardín", "wooded": "Arbolado", "on golf course": "En campo de golf", "golf course": "Campo de golf", "waterfront": "Frente al agua", "lake front": "Frente al lago", "lakefront": "Frente al lago", "pond": "Estanque", "creek": "Arroyo", "country": "Campo", "rural": "Rural",
    "attached": "Garaje unido a la casa", "detached": "Garaje separado", "built in": "Garaje integrado", "tuck under": "Garaje debajo de la casa", "carport": "Cochera techada", "off street": "Fuera de la calle", "on street": "En la calle", "heated": "Con calefacción", "insulated": "Con aislamiento", "public": "Pública", "city water": "Agua de la ciudad", "well": "Pozo", "private well": "Pozo privado", "rural water": "Agua rural", "public sewer": "Drenaje público", "septic": "Fosa séptica",
    "monthly": "mes", "quarterly": "trimestre", "annually": "año", "annual": "año", "yearly": "año", "semi-annually": "6 meses", "semiannually": "6 meses", "sq ft": "pies²", "square feet": "pies²", "sqft": "pies²", "acres": "acres", "acre": "acre",
    "pantry": "Despensa", "stone/stone veneer": "Piedra o revestimiento de piedra", "luxury vinyl plank": "Tablones de vinilo de lujo", "covered front porch": "Porche cubierto al frente", "cement hardboard": "Fibrocemento", "garden level": "Sótano con ventanas grandes (garden level)", "firepit": "Fogata exterior", "soaker tub": "Tina profunda", "pre-wired surround sound": "Cableado para sonido envolvente", "3-season porch": "Porche para tres estaciones", "stucco/drivit": "Estuco / Drivit", "rv storage": "Espacio para RV", "pre-wired high speed": "Cableado para internet rápido", "zoned": "Control por zonas", "step ceiling": "Techo escalonado", "full brick front": "Frente todo de ladrillo", "satellite tv": "TV por satélite", "in ground pool": "Alberca enterrada", "tandem": "Garaje en fila (tandem)", "tandem garage": "Garaje en fila (tandem)", "villa": "Villa", "no ac": "Sin aire acondicionado", "concrete block": "Bloque de concreto", "elevator": "Elevador", "invisible pet fence": "Cerca invisible para mascotas", "full brick house": "Casa toda de ladrillo", "shingle wood": "Tejas de madera", "retirement comm": "Comunidad para jubilados", "slate": "Pizarra", "outdoor kitchen": "Cocina exterior", "above grnd pool": "Alberca sobre el suelo", "fuel oil": "Aceite combustible", "marble": "Mármol", "dual fuel": "Dos combustibles", "tar and gravel": "Brea y grava", "will divide": "Se puede dividir", "attached garage": "Garaje unido a la casa", "detached garage": "Garaje separado", "other parking": "Otro estacionamiento", "precast concrete wall": "Muro de concreto prefabricado", "other - out of jurisdiction": "Otro, fuera de la jurisdicción", "gravity": "Por gravedad", "wall furnace": "Calentador de pared", "shouse": "Casa con taller (shouse)", "parking pad": "Espacio de estacionamiento", "private": "Privado", "dirt drive": "Entrada de tierra", "9 ft+ ceiling in ll": "Techo de 9 pies o más en el nivel inferior", "dirt": "Tierra"
  }/*END*/;

  function word(v) {
    var s = String(v).trim();
    return WORDS[s.toLowerCase().replace(/[–—]/g, '-').replace(/\s+/g, ' ')] || s;
  }
  // "Carpet,Tile" or ['Carpet', 'Tile'] -> "Alfombra, Azulejo"
  function words(v) {
    if (v === undefined || v === null || v === '') return v;
    return (Array.isArray(v) ? v.join(',') : String(v)).split(',').map(word).filter(Boolean).join(', ');
  }

  // Adds the button under the description. p: the <p> with the English text; full: the complete English text;
  // more: the "Ver más" button (optional)
  function button(p, id, full, more) {
    if (!p || !id || !window.fetch) return;
    var b = document.createElement('button'), note = document.createElement('p'), es = '', on = false;
    b.type = 'button'; b.className = 'mls-es-btn'; b.textContent = 'Ver en español';
    b.style.cssText = 'display:inline-block;margin:10px 0 0;padding:10px 18px;min-height:44px;font:inherit;font-weight:500;color:#13203b;background:#fff;border:1.5px solid #13203b;border-radius:10px;cursor:pointer';
    note.setAttribute('role', 'status'); note.style.cssText = 'margin:8px 0 0;font-size:.85em'; note.hidden = true;
    var last = more || p;
    last.insertAdjacentElement('afterend', note);
    last.insertAdjacentElement('afterend', b);
    b.style.clear = 'both'; if (more) b.style.marginLeft = '18px';
    function say(t) { note.textContent = t; note.hidden = !t; }
    function draw() {
      p.textContent = on ? es : full; p.lang = on ? 'es' : 'en';
      if (more) { more.style.display = 'none'; b.style.marginLeft = '0'; }
      b.textContent = on ? 'Ver original en inglés' : 'Ver en español';
      say(on ? 'Traducción automática; puede tener errores. El texto original en inglés es el oficial.' : '');
    }
    b.onclick = function () {
      if (es) { on = !on; draw(); return; }
      b.disabled = true; b.textContent = 'Traduciendo…'; say('');
      fetch('https://listings.605homesearch.com/es/' + encodeURIComponent(id))
        .then(function (r) { if (!r.ok) throw 0; return r.json(); })
        .then(function (d) { if (!d.text) throw 0; es = d.text; on = true; draw(); })
        .catch(function () { b.textContent = 'Ver en español'; say('La traducción no está disponible en este momento. Inténtelo más tarde.'); })
        .then(function () { b.disabled = false; });
    };
  }
  window.mlsEs = { words: words, button: button };
})();
