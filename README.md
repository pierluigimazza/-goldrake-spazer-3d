# SPACER — Intercettazione Vega

Fase 1 di un simulatore spaziale 3D. Dalle spalle di Actarus nella cabina dello Spacer, intercetta un minidisco di Vega in una fascia di asteroidi. Tre impatti neutralizzano il bersaglio, che rientra dopo pochi secondi per proseguire l’addestramento.

## Avvio

Richiede Node.js 20.19+ o 22.12+ e un browser con WebGL 2.

```sh
npm ci
npm run dev
```

Apri [localhost:3000](http://localhost:3000/) e attendi **Sistemi online**. Il gioco presenta il modulo di pilotaggio dall’esterno. Seleziona **Entra in cabina** per avvicinarti alla postazione e prendere i comandi dietro il parabrezza. Se hai attivato la riduzione del movimento nel sistema, la visuale passa subito alla posizione di volo.

Per eseguire in locale la build di produzione:

```sh
npm run build
npm run preview
```

L’anteprima usa la porta 3000. Chiudi il server di sviluppo prima di avviarla. Per aprirla da un iPad sulla stessa Wi-Fi, usa l’indirizzo IP del computer mostrato dal server, seguito da `:3000`, e tieni l’iPad in orizzontale.

## Comandi

| Input | Comando |
| --- | --- |
| Mouse | Orienta la mira nel cockpit |
| Clic sinistro o Spazio | Spara, anche tenendo premuto |
| W/S e A/D | Avanza, arretra e trasla lateralmente |
| Frecce | Orienta la mira da tastiera |
| Esc o **Pausa** | Sospendi l’addestramento, poi seleziona **Riprendi** per continuare |
| iPad in orizzontale | Trascina nella finestratura per mirare e premi **Spara**. I due gesti funzionano anche insieme. |

L’icona dell’altoparlante attiva l’audio sintetizzato degli impulsi e degli impatti.

## Scena e asset 3D

Three.js, React Three Fiber, WebGL 2, TypeScript e Vite formano il runtime. Il modulo di pilotaggio riprende la scocca azzurra a C delle foto, con due leve ad anello dorate, pannelli laterali ventilati e una console centrale gialla. La cabina ha un parabrezza panoramico tridimensionale con traversa diritta e raccordi diagonali, riflessi azzurri più visibili ai bordi e banchi di comandi rossi.

La visuale di volo è appena dietro il casco di Actarus, a destra della nuca. La camera guarda orizzontalmente attraverso il parabrezza e il campo visivo si allarga durante l’avvicinamento per includere i comandi sotto il mirino. Il casco ha una calotta grigia satinata, una cresta rossa arcuata e una visiera verde incassata nella maschera gialla a V. Le mappe PBR integrate nel GLB descrivono la trama della tuta, la grana della pelle e le finiture del casco. Il busto e il casco seguono le manovre e il rinculo, mentre la cinematica inversa tiene entrambe le mani in presa sulle leve.

Un gigante gassoso con anelli, una luna craterizzata, una nebulosa e gli asteroidi istanziati compongono l’esterno. Le luci, le riflessioni, le ombre, il bloom e le particelle sono calcolati nel browser.

Il minidisco di Vega è modellato dalle tre viste di riferimento. Lo scafo lenticolare verde e viola integra prese d’aria incassate, una deriva dorsale e ali gialle a freccia. La nave vira durante l’avvicinamento. Il mirino e gli impulsi intersecano la geometria del modello, incluse le pinne.

I sorgenti Blender modificabili sono in `assets/blender/`. I modelli GLB caricati dal gioco sono in `public/models/`. Per rigenerarli da Blender 4.3 o successivo:

```sh
blender --background --python scripts/blender/build_cockpit.py
blender --background --python scripts/blender/build_pilot_pod.py
blender --background --python scripts/blender/build_actarus.py
blender --background --python scripts/blender/build_vega.py
blender --background --python scripts/blender/build_asteroids.py
```

Per rigenerare le texture planetarie e della nebulosa con Python e i pacchetti NumPy, SciPy e Pillow:

```sh
python scripts/art/build_space_textures.py
```

## Screenshot

Catture della build di produzione in WebKit a 1440 × 900.

![Modulo di pilotaggio prima dell’ingresso in cabina](docs/screenshot/modulo-pilotaggio.png)

![Visuale di volo appena dietro il casco di Actarus](docs/screenshot/cockpit.png)

[Actarus in sterzata](docs/screenshot/sterzata.png) · [Confronto delle proporzioni](docs/screenshot/confronto-actarus.png)

![Aggancio e impatto sul minidisco di Vega](docs/screenshot/combattimento.png)

Render Blender del modello di gioco. [Casco a tre quarti](docs/screenshot/actarus-studio.png) · [Casco di profilo](docs/screenshot/casco-profilo.png) · [Schiena di Actarus](docs/screenshot/schiena-actarus.png)

## Viste del minidisco

Render Blender del GLB di gioco. [Vista dall’alto](docs/screenshot/minidisco-alto.png) · [Profilo](docs/screenshot/minidisco-profilo.png)

![Minidisco di Vega a tre quarti](docs/screenshot/minidisco-tre-quarti.png)
