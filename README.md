# SPACER — Intercettazione Vega

Simulatore spaziale 3D dalla cabina dello Spacer, con virate, looping e rollii a 360° sugli assi della nave. Vega lancia ondate miste di 10–15 minidischi da due baie. Attendi che la flotta si schieri e intercetta entrambe le varianti. La nave madre lancia una nuova ondata quando la precedente è stata abbattuta.

## Avvio

Richiede Node.js 20.19+ o 22.12+ e un browser con WebGL 2.

```sh
npm ci
npm run dev
```

Apri [localhost:3000](http://localhost:3000/) e attendi **Sistemi online**. Il gioco presenta il modulo di pilotaggio dall’esterno. Seleziona **Entra in cabina** per avvicinarti alla postazione e assistere al lancio. Se hai attivato la riduzione del movimento nel sistema, la visuale passa subito alla posizione di volo.

Questi comandi avviano in locale la build di produzione.

```sh
npm run build
npm run preview
```

L’anteprima usa la porta 3000. Chiudi il server di sviluppo prima di avviarla. Per aprirla da un iPad sulla stessa Wi-Fi, usa l’indirizzo IP del computer mostrato dal server, seguito da `:3000`, e tieni l’iPad in orizzontale.

## Comandi

| Input | Comando |
| --- | --- |
| Mouse | Sposta il puntatore dal centro per virare. Riportalo al centro per mantenere l’orientamento raggiunto. |
| Clic sinistro o Spazio | Spara con l’arma selezionata durante l’ingaggio, anche tenendo premuto |
| 1 / 2 / 3 | Seleziona Disintegratori, Lame rotanti o Missili perforanti |
| W/S e A/D | Avanza, arretra e trasla sugli assi della nave, anche a testa in giù |
| Frecce su/giù e sinistra/destra | Controlla beccheggio e imbardata |
| Q/E | Rollio a sinistra/destra |
| Esc o **Pausa** | Sospendi l’addestramento. Seleziona **Riprendi** per continuare oppure usa il pulsante di riavvio per iniziare una nuova sortita. |
| iPad in orizzontale | Trascina nella finestratura, tocca l’arma sulla console e tieni premuti i pulsanti di rollio, spinta e fuoco, anche contemporaneamente. |

L’icona dell’altoparlante attiva l’audio sintetizzato degli impulsi e degli impatti.

## Radar, aggancio e armi

Il radar della console destra mostra i contatti rispetto allo Spacer, a prua o a poppa. I tratti verticali indicano quali minidischi sono sopra o sotto. Il pulsante **Radar** ingrandisce la mappa. Il mirino indica la direzione del contatto selezionato quando esce dall’inquadratura.

Appena il mirino attraversa un minidisco, parte il conto alla rovescia di cinque secondi. I passaggi tra due fotogrammi contano anche durante le virate rapide. Il puntatore segue il bersaglio fino alla scadenza o all’abbattimento. Il timer si ferma in pausa. Durante l’aggancio puoi sparare, fare rollio, cambiare velocità e traslare. Allo scadere il comando della direzione torna al pilota. Sposta il mirino fuori dal bersaglio e poi ricentralo per riagganciarlo.

| Arma dello Spacer | Effetto |
| --- | --- |
| Disintegratori | Impulsi azzurri a ricarica rapida. Tre colpi per abbattere un minidisco intatto. |
| Lame rotanti | Dischi dentati in rotazione. Due colpi per abbattere un minidisco intatto. |
| Missili perforanti | Fusoliera allungata, quattro alette e punta a trivella. La ricarica è più lenta. Un colpo abbatte un minidisco intatto. |

I minidischi eseguono rollii e passaggi su tutti gli assi. La variante **Classico** spara raffiche laser rosse e la variante **Serpente** lancia missili guidati color ambra. Al momento del colpo, la luce in cabina e l’onda sul parabrezza indicano da dove è arrivato. I laser producono un bagliore azzurro e i missili un bagliore ambra. Gli scudi si ricaricano dopo alcuni secondi senza impatti. Se si esauriscono, seleziona **Nuova sortita** per ripartire.

## Scena e asset 3D

Three.js, React Three Fiber, WebGL 2, TypeScript e Vite formano il runtime. Il modulo di pilotaggio riprende la scocca azzurra a C delle foto, con due leve ad anello dorate, pannelli laterali ventilati e una console centrale gialla. La cabina ha un parabrezza panoramico tridimensionale con traversa diritta e raccordi diagonali, riflessi azzurri più visibili ai bordi e banchi di comandi rossi.

La visuale di volo è appena dietro il casco di Actarus, a destra della nuca. La camera guarda orizzontalmente attraverso il parabrezza e il campo visivo si allarga durante l’avvicinamento per includere i comandi sotto il mirino. Il casco ha una calotta grigia satinata, una cresta rossa arcuata e una visiera verde incassata nella maschera gialla a V. Le mappe PBR integrate nel GLB descrivono la trama della tuta, la grana della pelle e le finiture del casco. Il busto e il casco seguono le manovre e il rinculo, mentre la cinematica inversa tiene entrambe le mani in presa sulle leve.

Un gigante gassoso con anelli, una luna craterizzata, una nebulosa e gli asteroidi istanziati compongono l’esterno. Il cockpit e le navi hanno mappe PBR incorporate per colore, rugosità e microrilievo. In volo la cabina usa luci più basse e fredde, con gli strumenti illuminati. Quando un minidisco viene abbattuto, il lampo iniziale lascia spazio a un anello in espansione, frammenti incandescenti e fumo in dissolvenza.

La nave madre di Vega ha uno scafo magenta a pannelli radiali, derive indaco e due antenne contrapposte. Le baie illuminate ospitano i punti d’uscita dei minidischi. Il **Classico** ha scafo verde e viola, prese d’aria incassate e ali gialle. Il **Serpente** ha scafo giallo, due derive magenta e un collo segmentato con ottiche verdi. I minidischi riusano la geometria e i materiali di ciascuna variante mediante istanze. Il mirino e gli impulsi intersecano i modelli 3D, incluse le pinne.

I sorgenti Blender modificabili sono in `assets/blender/`. I modelli GLB caricati dal gioco sono in `public/models/`. Per rigenerarli da Blender 4.3 o successivo:

```sh
blender --background --python scripts/blender/build_cockpit.py
blender --background --python scripts/blender/build_pilot_pod.py
blender --background --python scripts/blender/build_actarus.py
blender --background --python scripts/blender/build_vega.py
blender --background --python scripts/blender/build_vega_serpente.py
blender --background --python scripts/blender/build_vega_carrier.py
blender --background --python scripts/blender/build_asteroids.py
```

Per rigenerare le texture planetarie e della nebulosa con Python e i pacchetti NumPy, SciPy e Pillow:

```sh
python scripts/art/build_space_textures.py
```

## Screenshot

Catture del gioco nel browser, anche in modalità touch su iPad emulato.

![Modulo di pilotaggio prima dell’ingresso in cabina](docs/screenshot/modulo-pilotaggio.png)

![Visuale di volo appena dietro il casco di Actarus](docs/screenshot/cockpit.png)

![La nave madre Vega durante il lancio dalle baie](docs/screenshot/lancio-vega.png)

![Formazione mista di minidischi prima dell’ingaggio](docs/screenshot/formazione-vega.png)

![Radar della consolle ingrandito, con minidischi dispersi e avviso laser](docs/screenshot/radar-vega.png)

![Volo rovesciato durante un rollio con spinta e fuoco simultanei su iPad emulato](docs/screenshot/volo-invertito.png)

![Aggancio e impatto sul minidisco di Vega](docs/screenshot/combattimento.png)

![Aggancio automatico con conto alla rovescia e mirino sul minidisco in movimento](docs/screenshot/aggancio-automatico.png)

[Aggancio al passaggio del mirino, fermato a 5,0 secondi per la cattura](docs/screenshot/aggancio-istantaneo.png)

![Esplosione di un minidisco con onda d’urto e detriti](docs/screenshot/esplosione-minidisco.png)

![Bagliore ambrato e onda direzionale dopo un missile sugli scudi](docs/screenshot/impatto-scudi.png)

![Lama rotante lanciata dallo Spacer su iPad emulato](docs/screenshot/lame-rotanti.png)

![Missile perforante appena lanciato dallo Spacer](docs/screenshot/lancio-missile-perforante.png)

[Modello del missile a tre quarti](docs/screenshot/missile-perforante.png)

Render Blender del modello di gioco. [Casco a tre quarti](docs/screenshot/actarus-studio.png) · [Casco di profilo](docs/screenshot/casco-profilo.png) · [Schiena di Actarus](docs/screenshot/schiena-actarus.png)

## Flotta Vega

Render Blender dei modelli di gioco. [Nave madre](docs/screenshot/vega-nave-madre.png) · [Minidischi Classico e Serpente](docs/screenshot/minidischi-vega.png)
