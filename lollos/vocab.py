"""Dizionario delle "cose" riconosciute nelle foto, sul modello delle categorie di Google Photos.

Ogni voce ha un'etichetta (come compare nell'app), le parole italiane con cui la si cerca
(singolari, plurali, sinonimi) e alcune descrizioni in inglese: il modello visivo viene
interrogato con tutte insieme, e questo lo rende molto più stabile di una parola sola.

Formato di ogni riga:  Etichetta | parole italiane | descrizioni inglesi
Per aggiungere una categoria basta aggiungere una riga e premere "Aggiorna la libreria".
Un'etichetta che inizia con ~ è una categoria "civetta": non compare nell'app, serve solo a
togliere alle altre le foto che altrimenti prenderebbero per sbaglio (es. il Colosseo da "Stadi").
"""
from __future__ import annotations

import re
import unicodedata

VERSION = 6

_TABLE = """
# Persone e momenti
Selfie | selfie, autoscatto | selfie, a person taking a selfie
Foto di gruppo | foto di gruppo, gruppo, gruppo di amici, amici, comitiva | group photo of friends posing together
Ritratti | ritratto, ritratti, primo piano | portrait of a person, close-up of a face
Bambini | bambino, bambina, bambini, neonato, neonata | little child, baby
Compleanni | compleanno, compleanni, torta di compleanno, candeline | birthday party, birthday cake with candles
Matrimoni | matrimonio, matrimoni, sposi, sposa, nozze | wedding, bride and groom
Feste | festa, feste, party, festeggiamenti, brindisi | party, people celebrating
Concerti | concerto, concerti, palco, live, festival musicale | concert, stage with lights and crowd
Natale | natale, albero di natale, presepe, luminarie, addobbi natalizi | christmas tree, christmas lights and decorations
Costumi e maschere | carnevale, halloween, costume, costumi, maschera, travestimento | people wearing costumes, carnival mask
Fuochi d'artificio | fuochi d artificio, fuochi artificiali, botti | fireworks in the night sky
Cerimonie | laurea, diploma, cerimonia, premiazione, premio | graduation ceremony, award ceremony
Manifestazioni | manifestazione, corteo, protesta, sciopero, folla | protest march, crowd of people in the street
Conferenze | conferenza, convegno, presentazione, seminario, relatore | conference, speaker presenting to an audience
Scuola | scuola, classe, aula, banchi, lezione | school classroom, students at desks

# Cibo e bevande
Cibo | cibo, piatto, piatti, pranzo, cena, mangiare | food, a plate of food, meal
Pizza | pizza, pizze, pizzeria | pizza
Pasta | pasta, spaghetti, carbonara, lasagne, gnocchi, ravioli, risotto | pasta dish, spaghetti
Panini e hamburger | panino, panini, hamburger, sandwich, kebab, hot dog, patatine | hamburger, sandwich, french fries
Dolci | dolce, dolci, torta, torte, dessert, pasticcini, tiramisu, biscotti, cornetto | dessert, cake, pastries
Gelato | gelato, gelati, gelateria | ice cream
Caffè | caffe, cappuccino, espresso, colazione, tazzina | coffee, cappuccino, cup of coffee
Bevande | bevanda, bevande, drink, cocktail, birra, vino, bicchiere, bottiglia, spritz, aperitivo | drink, glass of beer, cocktail, wine bottle
Frutta e verdura | frutta, verdura, verdure, insalata, mela, arancia, pomodori | fruit, vegetables, salad
Sushi | sushi, giapponese | sushi
Carne e grigliate | carne, bistecca, grigliata, barbecue, arrosto, salumi | grilled meat, steak, barbecue
Ristoranti | ristorante, ristoranti, trattoria, bar, pub, locale, tavolata | restaurant interior, people at a restaurant table
Supermercato | supermercato, spesa, scaffali, scaffale | supermarket shelves, grocery store

# Animali
Cani | cane, cani, cagnolino, cucciolo | dog, puppy
Gatti | gatto, gatti, gattino, micio | cat, kitten
Uccelli | uccello, uccelli, gabbiano, piccione, pappagallo, anatra, cigno | bird, seagull, pigeon, duck
Cavalli | cavallo, cavalli, pony | horse
Pesci | pesce, pesci, acquario | fish, aquarium
Insetti | insetto, insetti, farfalla, ape, ragno, formica, coccinella | insect, butterfly, bee, spider
Lumache | lumaca, lumache, chiocciola | snail, slug
Rettili | rettile, lucertola, serpente, tartaruga, geco | lizard, snake, turtle
Animali da fattoria | mucca, mucche, pecora, pecore, capra, maiale, gallina, fattoria, asino | cow, sheep, goat, farm animals
Animali selvatici | cervo, cinghiale, volpe, scoiattolo, elefante, giraffa, leone, scimmia, zoo, orso | wild animal, deer, zoo animal

# Natura e paesaggi
Mare | mare, oceano, costa | the sea, ocean, coastline
Spiagge | spiaggia, spiagge, lido, ombrelloni | beach, sandy beach with umbrellas
Montagne | montagna, montagne, monti, vetta, cima, alpi, dolomiti | mountains, mountain peak, alpine landscape
Laghi | lago, laghi | lake
Fiumi | fiume, fiumi, torrente, ruscello | river, stream
Cascate | cascata, cascate | waterfall
Boschi | bosco, boschi, foresta, pineta, sottobosco | forest, woods
Alberi | albero, alberi | tree
Fiori | fiore, fiori, fioritura, rosa, margherita | flowers, flower close-up
Piante | pianta, piante, foglie, foglia, cactus, vaso | plant, leaves, potted plant
Campagna | campagna, prato, prati, campo, campi, collina, colline, vigneto | countryside, meadow, green hills, field
Tramonti | tramonto, tramonti, alba, crepuscolo | sunset, sunrise
Cielo | cielo, nuvole, nuvola | sky with clouds
Luna e stelle | luna, stelle, cielo stellato, via lattea | the moon, starry night sky
Neve | neve, nevicata, innevato, innevata | snow, snowy landscape
Pioggia | pioggia, temporale, piove | rain, rainy street
Nebbia | nebbia, foschia | fog, misty landscape
Arcobaleni | arcobaleno, arcobaleni | rainbow
Grotte | grotta, grotte, caverna | cave
Scogliere e rocce | scogliera, scogli, roccia, rocce, falesia | rocky cliff, rocks by the sea
Panorami | panorama, panorami, vista, veduta, belvedere | panoramic view from above, scenic viewpoint

# Luoghi e architettura
Città | citta, strada, strade, via, vicolo, centro storico | city street, old town street
Monumenti | monumento, monumenti | famous monument, landmark
Chiese | chiesa, chiese, cattedrale, duomo, basilica, cupola, navata | church, cathedral, church interior
Castelli | castello, castelli, fortezza, rocca | castle, fortress
Rovine antiche | rovine, resti, scavi, sito archeologico, archeologia, tempio, colonne, foro | ancient roman ruins, archaeological site
~Anfiteatri | anfiteatro, anfiteatri, arena romana | a roman amphitheatre with rows of arches, inside an ancient amphitheatre arena
Ponti | ponte, ponti | bridge
Torri | torre, torri, campanile | tower, bell tower
Grattacieli | grattacielo, grattacieli, skyline | skyscrapers, city skyline
Piazze | piazza, piazze | town square, piazza
Fontane | fontana, fontane | fountain
Statue | statua, statue, scultura, sculture, busto | statue, marble sculpture
Musei | museo, musei, mostra, esposizione, galleria | museum interior, exhibition
Dipinti | quadro, quadri, dipinto, dipinti, affresco, affreschi, pittura | painting, fresco, artwork in a frame
Stadi | stadio, stadi, curva, tribuna, spalti | modern football stadium with stands and a pitch, sports arena with spectators
Stazioni | stazione, stazioni, binario, binari | train station platform, railway station
Aeroporti | aeroporto, aeroporti, gate, terminal | airport terminal
Porti | porto, porti, molo, darsena | harbor, port with boats
Parchi | parco, parchi, giardino, giardini | park, public garden
Parchi divertimento | giostra, giostre, luna park, parco giochi, ruota panoramica, montagne russe | amusement park ride, ferris wheel, playground
Piscine | piscina, piscine | swimming pool
Camere | camera, camera da letto, stanza, letto, hotel, albergo, ostello | bedroom, hotel room
Case e interni | casa, salotto, soggiorno, cucina, bagno, interno | living room, kitchen, home interior
Scrivanie e uffici | ufficio, scrivania, postazione | office desk, workspace with computer
Negozi | negozio, negozi, vetrina, centro commerciale, bancarella, mercato | shop, store window, market stall
Palestre | palestra, pesi | gym, fitness equipment
Cantieri | cantiere, lavori, gru, impalcatura | construction site, crane

# Trasporti
Auto | auto, automobile, automobili, macchina, macchine, vettura | car, parked cars
Moto | moto, motocicletta, scooter, vespa, motorino | motorcycle, scooter
Biciclette | bicicletta, biciclette, bici | bicycle
Treni | treno, treni, vagone, locomotiva, frecciarossa | train, train carriage
Metro e tram | metro, metropolitana, tram | subway train, tram
Autobus | autobus, bus, pullman, corriera | bus, coach
Aerei | aereo, aerei, aeroplano, volo, finestrino dell aereo | airplane, view from an airplane window
Barche | barca, barche, nave, navi, traghetto, yacht, gommone, veliero | boat, ship, ferry
Monopattini | monopattino, monopattini | electric scooter
Interni di veicoli | cruscotto, volante, abitacolo, sedile | car interior, dashboard, seats inside a train

# Sport e tempo libero
Calcio | calcio, partita, pallone, calcetto | soccer match, football pitch
Sci | sci, sciare, snowboard, pista da sci, seggiovia | skiing, ski slope, ski lift
Nuoto | nuoto, nuotare, tuffo, tuffi | swimming, person diving into water
Escursioni | escursione, escursioni, trekking, sentiero, camminata, passeggiata | hiking trail, people hiking
Arrampicata | arrampicata, scalata, ferrata | rock climbing
Basket | basket, pallacanestro, canestro | basketball
Tennis | tennis, padel, racchetta | tennis court
Pallavolo | pallavolo, volley, beach volley | volleyball
Corsa | corsa, maratona, correre | running race, marathon
Videogiochi | videogioco, videogiochi, playstation, xbox, nintendo, console, gaming, joystick | video game screen, game console and controller, video game box
Giochi da tavolo | gioco da tavolo, carte, scacchi, dadi, puzzle | board game, playing cards, chess
Strumenti musicali | chitarra, pianoforte, tastiera, batteria, violino, strumento musicale | guitar, piano, musical instrument
Cinema e teatro | cinema, teatro, spettacolo, sipario | theater stage, cinema screen
Campeggio | campeggio, tenda, tende, falo | camping tent, campfire
Foto aeree | drone, vista dall alto, aerea, dall alto | aerial drone view from above

# Oggetti
Libri | libro, libri, libreria, romanzo | book, bookshelf
Computer | computer, pc, portatile, laptop, monitor, tastiera, schermo | laptop, computer monitor and keyboard
Telefoni | telefono, telefoni, smartphone, cellulare | smartphone, mobile phone
Elettronica | circuito, circuiti, scheda elettronica, arduino, componenti, saldatura, cavi | electronic circuit board, wires and components
Vestiti | vestito, vestiti, abito, maglietta, felpa, giacca, camicia, outfit | clothes, t-shirt, outfit
Scarpe | scarpa, scarpe, sneakers, stivali | shoes, sneakers
Orologi e gioielli | orologio, orologi, gioiello, gioielli, anello, collana | wristwatch, jewelry
Occhiali | occhiali, occhiali da sole | glasses, sunglasses
Giocattoli | giocattolo, giocattoli, lego, peluche, modellino | toy, lego bricks, plush toy
Mobili | mobile, mobili, sedia, tavolo, divano, armadio | furniture, chair, table, sofa
Attrezzi | attrezzo, attrezzi, utensili, cacciavite, trapano, martello | tools, screwdriver, drill
Soldi | soldi, banconote, monete, denaro, contanti | money, banknotes, coins
Zaini e valigie | zaino, zaini, valigia, valigie, bagagli, trolley | backpack, suitcase, luggage
Bandiere | bandiera, bandiere | flag
Robot | robot, braccio robotico | robot
Fotocamere | macchina fotografica, fotocamera, obiettivo, gopro | camera, camera lens
Trofei e medaglie | trofeo, coppa, medaglia, medaglie | trophy, medal

# Documenti e schermate
Screenshot | screenshot, schermata, schermate, cattura schermo | screenshot of a phone screen
Documenti | documento, documenti, modulo, foglio, fogli, lettera, certificato, contratto | printed document, form, sheet of paper with text
Appunti | appunti, quaderno, quaderni, scritto a mano, compiti, esercizi, manoscritto | handwritten notes, notebook page with handwriting
Lavagne | lavagna, lavagne | blackboard with writing, whiteboard
Scontrini | scontrino, scontrini, ricevuta, ricevute, fattura | receipt
Biglietti | biglietto, biglietti, ticket, carta d imbarco | ticket, boarding pass
Tessere e documenti d'identità | tessera, tessere, carta d identita, passaporto, patente, badge | id card, passport, driving license
Mappe | mappa, mappe, cartina, piantina | map
Cartelli | cartello, cartelli, segnale, insegna, targa, indicazioni | street sign, signboard
Menu | menu, listino | restaurant menu
Poster e locandine | poster, locandina, manifesto, volantino, cartellone | poster, flyer, billboard
Slide | slide, diapositiva, diapositive, proiettore, proiezione | presentation slide on a projector screen
Grafici e tabelle | grafico, grafici, diagramma, tabella, schema | chart, graph, table of data
Codici QR | qr, codice qr, codice a barre | qr code, barcode
Meme | meme, vignetta, fumetto | meme with caption text, comic
Disegni | disegno, disegni, schizzo, illustrazione | drawing, pencil sketch
Matematica | matematica, formula, formule, equazione, equazioni, calcoli | math equations, handwritten formulas
Giornali | giornale, giornali, articolo, rivista, pagina di libro | newspaper article, magazine page, page of a book
Chat | chat, conversazione, messaggi, whatsapp | screenshot of a chat conversation with message bubbles
"""


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _parse() -> list[dict]:
    out, group = [], ""
    for line in _TABLE.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            group = line[1:].strip()
            continue
        label, it, en = (p.strip() for p in line.split("|"))
        hidden = label.startswith("~")
        label = label.lstrip("~")
        it_words = [w.strip() for w in it.split(",") if w.strip()]
        en_words = [w.strip() for w in en.split(",") if w.strip()]
        prompts = [it_words[0], f"una foto di {it_words[0]}"] + [f"una foto di {w}" for w in it_words[1:3]]
        prompts += [f"a photo of {w}" for w in en_words]
        out.append({"key": norm(label).replace(" ", "-"), "label": label, "group": group, "hidden": hidden,
                    "words": sorted({norm(label), *(norm(w) for w in it_words)}, key=lambda w: -len(w)),
                    "prompts": prompts})
    return out


CONCEPTS: list[dict] = _parse()
BY_KEY = {c["key"]: c for c in CONCEPTS if not c["hidden"]}
# parola o espressione cercata -> categoria
WORDS: dict[str, str] = {}
for _c in CONCEPTS:
    if _c["hidden"]:
        continue
    for _w in _c["words"]:
        WORDS.setdefault(_w, _c["key"])
