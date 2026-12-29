"""Dizionario delle "cose" riconosciute nelle foto, sul modello delle categorie di Google Photos.

Ogni voce ha un'etichetta (come compare nell'app), le parole italiane con cui la si cerca
(singolari, plurali, sinonimi) e alcune descrizioni in inglese: il modello visivo viene
interrogato con tutte insieme, e questo lo rende molto più stabile di una parola sola.
L'ultima colonna serve quando l'app è in inglese: etichetta e parole con cui si cerca.

Formato di ogni riga:  Etichetta | parole italiane | descrizioni inglesi | Etichetta inglese: parole inglesi
Per aggiungere una categoria basta aggiungere una riga e premere "Aggiorna la libreria".
Un'etichetta che inizia con ~ è una categoria "civetta": non compare nell'app, serve solo a
togliere alle altre le foto che altrimenti prenderebbero per sbaglio (es. il Colosseo da "Stadi").
"""
from __future__ import annotations

import re
import unicodedata

from . import i18n

VERSION = 6

_TABLE = """
# Persone e momenti
Selfie | selfie, autoscatto | selfie, a person taking a selfie | Selfies: selfie, self portrait
Foto di gruppo | foto di gruppo, gruppo, gruppo di amici, amici, comitiva | group photo of friends posing together | Group photos: group photo, group photos, group, friends
Ritratti | ritratto, ritratti, primo piano | portrait of a person, close-up of a face | Portraits: portrait, close up, headshot
Bambini | bambino, bambina, bambini, neonato, neonata | little child, baby | Children: child, children, kid, kids, baby, babies, toddler, boy, girl
Compleanni | compleanno, compleanni, torta di compleanno, candeline | birthday party, birthday cake with candles | Birthdays: birthday, birthday cake, birthday party, candles
Matrimoni | matrimonio, matrimoni, sposi, sposa, nozze | wedding, bride and groom | Weddings: wedding, bride, groom, marriage
Feste | festa, feste, party, festeggiamenti, brindisi | party, people celebrating | Parties: party, celebration, toast
Concerti | concerto, concerti, palco, live, festival musicale | concert, stage with lights and crowd | Concerts: concert, gig, stage, live music, music festival
Natale | natale, albero di natale, presepe, luminarie, addobbi natalizi | christmas tree, christmas lights and decorations | Christmas: christmas tree, nativity scene, christmas lights, christmas decorations
Costumi e maschere | carnevale, halloween, costume, costumi, maschera, travestimento | people wearing costumes, carnival mask | Costumes and masks: costume, costumes, mask, masks, carnival, halloween, fancy dress
Fuochi d'artificio | fuochi d artificio, fuochi artificiali, botti | fireworks in the night sky | Fireworks: firework, fireworks
Cerimonie | laurea, diploma, cerimonia, premiazione, premio | graduation ceremony, award ceremony | Ceremonies: ceremony, graduation, award, prize giving
Manifestazioni | manifestazione, corteo, protesta, sciopero, folla | protest march, crowd of people in the street | Demonstrations: demonstration, protest, rally, parade, strike, crowd
Conferenze | conferenza, convegno, presentazione, seminario, relatore | conference, speaker presenting to an audience | Conferences: conference, talk, lecture, seminar, speaker, keynote
Scuola | scuola, classe, aula, banchi, lezione | school classroom, students at desks | School: classroom, class, lesson, desks

# Cibo e bevande
Cibo | cibo, piatto, piatti, pranzo, cena, mangiare | food, a plate of food, meal | Food: dish, dishes, plate, meal, lunch, dinner
Pizza | pizza, pizze, pizzeria | pizza | Pizza: pizzas, pizzeria
Pasta | pasta, spaghetti, carbonara, lasagne, gnocchi, ravioli, risotto | pasta dish, spaghetti | Pasta: spaghetti, carbonara, lasagne, lasagna, gnocchi, ravioli, risotto
Panini e hamburger | panino, panini, hamburger, sandwich, kebab, hot dog, patatine | hamburger, sandwich, french fries | Sandwiches and burgers: sandwich, sandwiches, burger, burgers, hamburger, kebab, hot dog, fries, chips
Dolci | dolce, dolci, torta, torte, dessert, pasticcini, tiramisu, biscotti, cornetto | dessert, cake, pastries | Desserts: dessert, cake, cakes, pastry, pastries, sweets, tiramisu, cookie, cookies, biscuits, croissant
Gelato | gelato, gelati, gelateria | ice cream | Ice cream: gelato, ice creams
Caffè | caffe, cappuccino, espresso, colazione, tazzina | coffee, cappuccino, cup of coffee | Coffee: cappuccino, espresso, breakfast, coffee cup
Bevande | bevanda, bevande, drink, cocktail, birra, vino, bicchiere, bottiglia, spritz, aperitivo | drink, glass of beer, cocktail, wine bottle | Drinks: drink, cocktail, cocktails, beer, wine, glass, bottle, spritz, aperitif
Frutta e verdura | frutta, verdura, verdure, insalata, mela, arancia, pomodori | fruit, vegetables, salad | Fruit and vegetables: fruit, vegetable, vegetables, salad, apple, orange, tomatoes
Sushi | sushi, giapponese | sushi | Sushi: japanese food
Carne e grigliate | carne, bistecca, grigliata, barbecue, arrosto, salumi | grilled meat, steak, barbecue | Meat and barbecue: meat, steak, barbecue, bbq, grill, roast, cold cuts
Ristoranti | ristorante, ristoranti, trattoria, bar, pub, locale, tavolata | restaurant interior, people at a restaurant table | Restaurants: restaurant, trattoria, bar, pub, cafe, eating out
Supermercato | supermercato, spesa, scaffali, scaffale | supermarket shelves, grocery store | Supermarket: supermarkets, groceries, grocery store, shelves

# Animali
Cani | cane, cani, cagnolino, cucciolo | dog, puppy | Dogs: dog, puppy, puppies
Gatti | gatto, gatti, gattino, micio | cat, kitten | Cats: cat, kitten, kittens, kitty
Uccelli | uccello, uccelli, gabbiano, piccione, pappagallo, anatra, cigno | bird, seagull, pigeon, duck | Birds: bird, seagull, seagulls, pigeon, pigeons, parrot, duck, ducks, swan
Cavalli | cavallo, cavalli, pony | horse | Horses: horse, pony, ponies
Pesci | pesce, pesci, acquario | fish, aquarium | Fish: fishes, aquarium
Insetti | insetto, insetti, farfalla, ape, ragno, formica, coccinella | insect, butterfly, bee, spider | Insects: insect, bug, bugs, butterfly, butterflies, bee, spider, ant, ladybird, ladybug
Lumache | lumaca, lumache, chiocciola | snail, slug | Snails: snail, slug, slugs
Rettili | rettile, lucertola, serpente, tartaruga, geco | lizard, snake, turtle | Reptiles: reptile, lizard, snake, turtle, tortoise, gecko
Animali da fattoria | mucca, mucche, pecora, pecore, capra, maiale, gallina, fattoria, asino | cow, sheep, goat, farm animals | Farm animals: farm animal, cow, cows, sheep, goat, goats, pig, pigs, hen, chicken, farm, donkey
Animali selvatici | cervo, cinghiale, volpe, scoiattolo, elefante, giraffa, leone, scimmia, zoo, orso | wild animal, deer, zoo animal | Wild animals: wild animal, wildlife, deer, boar, fox, squirrel, elephant, giraffe, lion, monkey, zoo, bear

# Natura e paesaggi
Mare | mare, oceano, costa | the sea, ocean, coastline | Sea: the sea, ocean, coast, seaside
Spiagge | spiaggia, spiagge, lido, ombrelloni | beach, sandy beach with umbrellas | Beaches: beach, seashore, umbrellas
Montagne | montagna, montagne, monti, vetta, cima, alpi, dolomiti | mountains, mountain peak, alpine landscape | Mountains: mountain, peak, summit, alps, dolomites
Laghi | lago, laghi | lake | Lakes: lake
Fiumi | fiume, fiumi, torrente, ruscello | river, stream | Rivers: river, stream, creek
Cascate | cascata, cascate | waterfall | Waterfalls: waterfall
Boschi | bosco, boschi, foresta, pineta, sottobosco | forest, woods | Woods: wood, forest, forests, woodland, pine forest
Alberi | albero, alberi | tree | Trees: tree
Fiori | fiore, fiori, fioritura, rosa, margherita | flowers, flower close-up | Flowers: flower, blossom, bloom, rose, daisy
Piante | pianta, piante, foglie, foglia, cactus, vaso | plant, leaves, potted plant | Plants: plant, leaf, leaves, cactus, potted plant
Campagna | campagna, prato, prati, campo, campi, collina, colline, vigneto | countryside, meadow, green hills, field | Countryside: meadow, meadows, field, fields, hill, hills, vineyard
Tramonti | tramonto, tramonti, alba, crepuscolo | sunset, sunrise | Sunsets: sunset, sunrise, dawn, dusk, twilight
Cielo | cielo, nuvole, nuvola | sky with clouds | Sky: cloud, clouds
Luna e stelle | luna, stelle, cielo stellato, via lattea | the moon, starry night sky | Moon and stars: moon, star, stars, starry sky, night sky, milky way
Neve | neve, nevicata, innevato, innevata | snow, snowy landscape | Snow: snowfall, snowy
Pioggia | pioggia, temporale, piove | rain, rainy street | Rain: storm, thunderstorm, rainy, raining
Nebbia | nebbia, foschia | fog, misty landscape | Fog: mist, haze, foggy, misty
Arcobaleni | arcobaleno, arcobaleni | rainbow | Rainbows: rainbow
Grotte | grotta, grotte, caverna | cave | Caves: cave, cavern, grotto
Scogliere e rocce | scogliera, scogli, roccia, rocce, falesia | rocky cliff, rocks by the sea | Cliffs and rocks: cliff, cliffs, rock, rocks
Panorami | panorama, panorami, vista, veduta, belvedere | panoramic view from above, scenic viewpoint | Views: view, panorama, panoramas, vista, scenic view, lookout, viewpoint

# Luoghi e architettura
Città | citta, strada, strade, via, vicolo, centro storico | city street, old town street | City: cities, street, streets, road, alley, old town, town
Monumenti | monumento, monumenti | famous monument, landmark | Monuments: monument, landmark, landmarks
Chiese | chiesa, chiese, cattedrale, duomo, basilica, cupola, navata | church, cathedral, church interior | Churches: church, cathedral, cathedrals, basilica, dome, nave
Castelli | castello, castelli, fortezza, rocca | castle, fortress | Castles: castle, fortress, fort
Rovine antiche | rovine, resti, scavi, sito archeologico, archeologia, tempio, colonne, foro | ancient roman ruins, archaeological site | Ancient ruins: ruins, ruin, remains, excavation, archaeological site, archaeology, temple, columns, forum
~Anfiteatri | anfiteatro, anfiteatri, arena romana | a roman amphitheatre with rows of arches, inside an ancient amphitheatre arena | Amphitheatres: amphitheatre, amphitheater, roman arena
Ponti | ponte, ponti | bridge | Bridges: bridge
Torri | torre, torri, campanile | tower, bell tower | Towers: tower, bell tower
Grattacieli | grattacielo, grattacieli, skyline | skyscrapers, city skyline | Skyscrapers: skyscraper, skyline
Piazze | piazza, piazze | town square, piazza | Squares: square, town square, piazza
Fontane | fontana, fontane | fountain | Fountains: fountain
Statue | statua, statue, scultura, sculture, busto | statue, marble sculpture | Statues: statue, sculpture, sculptures, bust
Musei | museo, musei, mostra, esposizione, galleria | museum interior, exhibition | Museums: museum, exhibition, exhibit, gallery
Dipinti | quadro, quadri, dipinto, dipinti, affresco, affreschi, pittura | painting, fresco, artwork in a frame | Paintings: painting, picture frame, fresco, frescoes, artwork
Stadi | stadio, stadi, curva, tribuna, spalti | modern football stadium with stands and a pitch, sports arena with spectators | Stadiums: stadium, stands, sports arena
Stazioni | stazione, stazioni, binario, binari | train station platform, railway station | Stations: station, train station, railway station, platform
Aeroporti | aeroporto, aeroporti, gate, terminal | airport terminal | Airports: airport, gate, terminal
Porti | porto, porti, molo, darsena | harbor, port with boats | Harbours: harbour, harbor, port, pier, dock, marina
Parchi | parco, parchi, giardino, giardini | park, public garden | Parks: park, garden, gardens
Parchi divertimento | giostra, giostre, luna park, parco giochi, ruota panoramica, montagne russe | amusement park ride, ferris wheel, playground | Amusement parks: amusement park, theme park, merry go round, carousel, playground, ferris wheel, roller coaster
Piscine | piscina, piscine | swimming pool | Swimming pools: swimming pool, pool, pools
Camere | camera, camera da letto, stanza, letto, hotel, albergo, ostello | bedroom, hotel room | Bedrooms: bedroom, room, bed, hotel, hotel room, hostel
Case e interni | casa, salotto, soggiorno, cucina, bagno, interno | living room, kitchen, home interior | Homes and interiors: home, house, living room, kitchen, bathroom, interior
Scrivanie e uffici | ufficio, scrivania, postazione | office desk, workspace with computer | Desks and offices: desk, office, workspace, workstation
Negozi | negozio, negozi, vetrina, centro commerciale, bancarella, mercato | shop, store window, market stall | Shops: shop, store, stores, shop window, shopping centre, shopping mall, mall, stall, market
Palestre | palestra, pesi | gym, fitness equipment | Gyms: gym, weights, fitness
Cantieri | cantiere, lavori, gru, impalcatura | construction site, crane | Construction sites: construction site, building site, crane, scaffolding

# Trasporti
Auto | auto, automobile, automobili, macchina, macchine, vettura | car, parked cars | Cars: car, automobile, vehicle
Moto | moto, motocicletta, scooter, vespa, motorino | motorcycle, scooter | Motorcycles: motorcycle, motorbike, motorbikes, scooter, vespa, moped
Biciclette | bicicletta, biciclette, bici | bicycle | Bicycles: bicycle, bike, bikes
Treni | treno, treni, vagone, locomotiva, frecciarossa | train, train carriage | Trains: train, carriage, locomotive
Metro e tram | metro, metropolitana, tram | subway train, tram | Metro and trams: metro, subway, underground, tube, tram, trams, streetcar
Autobus | autobus, bus, pullman, corriera | bus, coach | Buses: bus, coach, coaches
Aerei | aereo, aerei, aeroplano, volo, finestrino dell aereo | airplane, view from an airplane window | Aeroplanes: aeroplane, airplane, airplanes, plane, planes, flight, aircraft, plane window
Barche | barca, barche, nave, navi, traghetto, yacht, gommone, veliero | boat, ship, ferry | Boats: boat, ship, ships, ferry, yacht, dinghy, sailing boat, sailboat
Monopattini | monopattino, monopattini | electric scooter | Electric scooters: electric scooter, e scooter, kick scooter
Interni di veicoli | cruscotto, volante, abitacolo, sedile | car interior, dashboard, seats inside a train | Vehicle interiors: dashboard, steering wheel, car interior, seat

# Sport e tempo libero
Calcio | calcio, partita, pallone, calcetto | soccer match, football pitch | Football: soccer, football match, soccer match, football pitch
Sci | sci, sciare, snowboard, pista da sci, seggiovia | skiing, ski slope, ski lift | Skiing: ski, skis, snowboard, snowboarding, ski slope, chairlift
Nuoto | nuoto, nuotare, tuffo, tuffi | swimming, person diving into water | Swimming: swim, dive, diving
Escursioni | escursione, escursioni, trekking, sentiero, camminata, passeggiata | hiking trail, people hiking | Hikes: hike, hiking, trekking, trail, walk
Arrampicata | arrampicata, scalata, ferrata | rock climbing | Climbing: rock climbing, climb, via ferrata
Basket | basket, pallacanestro, canestro | basketball | Basketball: basketball hoop
Tennis | tennis, padel, racchetta | tennis court | Tennis: padel, racket
Pallavolo | pallavolo, volley, beach volley | volleyball | Volleyball: beach volley, beach volleyball
Corsa | corsa, maratona, correre | running race, marathon | Running: run, race, marathon
Videogiochi | videogioco, videogiochi, playstation, xbox, nintendo, console, gaming, joystick | video game screen, game console and controller, video game box | Video games: video game, videogame, videogames, playstation, xbox, nintendo, console, gaming, joystick
Giochi da tavolo | gioco da tavolo, carte, scacchi, dadi, puzzle | board game, playing cards, chess | Board games: board game, cards, playing cards, chess, dice, puzzle
Strumenti musicali | chitarra, pianoforte, tastiera, batteria, violino, strumento musicale | guitar, piano, musical instrument | Musical instruments: musical instrument, guitar, piano, drums, violin
Cinema e teatro | cinema, teatro, spettacolo, sipario | theater stage, cinema screen | Cinema and theatre: cinema, theatre, theater, movie theater, show, stage curtain
Campeggio | campeggio, tenda, tende, falo | camping tent, campfire | Camping: campsite, tent, tents, campfire, bonfire
Foto aeree | drone, vista dall alto, aerea, dall alto | aerial drone view from above | Aerial photos: aerial, aerial photo, aerial view, drone, from above

# Oggetti
Libri | libro, libri, libreria, romanzo | book, bookshelf | Books: book, bookshelf, novel, library
Computer | computer, pc, portatile, laptop, monitor, tastiera, schermo | laptop, computer monitor and keyboard | Computers: pc, laptop, monitor, keyboard, screen
Telefoni | telefono, telefoni, smartphone, cellulare | smartphone, mobile phone | Phones: phone, telephone, smartphone, cell phone, mobile phone, mobile
Elettronica | circuito, circuiti, scheda elettronica, arduino, componenti, saldatura, cavi | electronic circuit board, wires and components | Electronics: circuit, circuits, circuit board, arduino, components, soldering, cables, wires
Vestiti | vestito, vestiti, abito, maglietta, felpa, giacca, camicia, outfit | clothes, t-shirt, outfit | Clothes: clothing, dress, shirt, t shirt, hoodie, jacket, outfit
Scarpe | scarpa, scarpe, sneakers, stivali | shoes, sneakers | Shoes: shoe, sneakers, trainers, boots
Orologi e gioielli | orologio, orologi, gioiello, gioielli, anello, collana | wristwatch, jewelry | Watches and jewellery: watch, watches, clock, jewellery, jewelry, ring, necklace
Occhiali | occhiali, occhiali da sole | glasses, sunglasses | Glasses: sunglasses, eyeglasses
Giocattoli | giocattolo, giocattoli, lego, peluche, modellino | toy, lego bricks, plush toy | Toys: toy, lego, plush, soft toy, scale model
Mobili | mobile, mobili, sedia, tavolo, divano, armadio | furniture, chair, table, sofa | Furniture: chair, table, sofa, couch, wardrobe
Attrezzi | attrezzo, attrezzi, utensili, cacciavite, trapano, martello | tools, screwdriver, drill | Tools: tool, screwdriver, drill, hammer
Soldi | soldi, banconote, monete, denaro, contanti | money, banknotes, coins | Money: cash, banknotes, coins, coin
Zaini e valigie | zaino, zaini, valigia, valigie, bagagli, trolley | backpack, suitcase, luggage | Backpacks and suitcases: backpack, rucksack, suitcase, luggage, baggage, trolley
Bandiere | bandiera, bandiere | flag | Flags: flag
Robot | robot, braccio robotico | robot | Robots: robot, robotic arm
Fotocamere | macchina fotografica, fotocamera, obiettivo, gopro | camera, camera lens | Cameras: camera, lens, gopro
Trofei e medaglie | trofeo, coppa, medaglia, medaglie | trophy, medal | Trophies and medals: trophy, cup, medal

# Documenti e schermate
Screenshot | screenshot, schermata, schermate, cattura schermo | screenshot of a phone screen | Screenshots: screenshot, screen capture, screen shot
Documenti | documento, documenti, modulo, foglio, fogli, lettera, certificato, contratto | printed document, form, sheet of paper with text | Documents: document, form, paper, sheet, letter, certificate, contract
Appunti | appunti, quaderno, quaderni, scritto a mano, compiti, esercizi, manoscritto | handwritten notes, notebook page with handwriting | Notes: note, notebook, handwriting, handwritten, homework, exercises
Lavagne | lavagna, lavagne | blackboard with writing, whiteboard | Blackboards: blackboard, whiteboard, chalkboard
Scontrini | scontrino, scontrini, ricevuta, ricevute, fattura | receipt | Receipts: receipt, invoice, bill
Biglietti | biglietto, biglietti, ticket, carta d imbarco | ticket, boarding pass | Tickets: ticket, boarding pass
Tessere e documenti d'identità | tessera, tessere, carta d identita, passaporto, patente, badge | id card, passport, driving license | Cards and IDs: id card, identity card, passport, driving licence, driver license, badge
Mappe | mappa, mappe, cartina, piantina | map | Maps: map, floor plan
Cartelli | cartello, cartelli, segnale, insegna, targa, indicazioni | street sign, signboard | Signs: sign, road sign, street sign, signboard, plaque, directions
Menu | menu, listino | restaurant menu | Menus: menu, price list
Poster e locandine | poster, locandina, manifesto, volantino, cartellone | poster, flyer, billboard | Posters: poster, flyer, leaflet, billboard
Slide | slide, diapositiva, diapositive, proiettore, proiezione | presentation slide on a projector screen | Slides: slide, projector, presentation
Grafici e tabelle | grafico, grafici, diagramma, tabella, schema | chart, graph, table of data | Charts and tables: chart, graph, graphs, diagram, table of data, data table
Codici QR | qr, codice qr, codice a barre | qr code, barcode | QR codes: qr, qr code, barcode, barcodes
Meme | meme, vignetta, fumetto | meme with caption text, comic | Memes: meme, comic, comics, cartoon
Disegni | disegno, disegni, schizzo, illustrazione | drawing, pencil sketch | Drawings: drawing, sketch, sketches, illustration
Matematica | matematica, formula, formule, equazione, equazioni, calcoli | math equations, handwritten formulas | Maths: math, mathematics, formula, formulas, equation, equations, calculations
Giornali | giornale, giornali, articolo, rivista, pagina di libro | newspaper article, magazine page, page of a book | Newspapers: newspaper, article, magazine, book page
Chat | chat, conversazione, messaggi, whatsapp | screenshot of a chat conversation with message bubbles | Chats: chat, conversation, messages, whatsapp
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
        label, it, en, english = (p.strip() for p in line.split("|"))
        hidden = label.startswith("~")
        label = label.lstrip("~")
        it_words = [w.strip() for w in it.split(",") if w.strip()]
        en_words = [w.strip() for w in en.split(",") if w.strip()]
        prompts = [it_words[0], f"una foto di {it_words[0]}"] + [f"una foto di {w}" for w in it_words[1:3]]
        prompts += [f"a photo of {w}" for w in en_words]
        label_en, _, words_en = english.partition(": ")
        out.append({"key": norm(label).replace(" ", "-"), "group": group, "hidden": hidden,
                    "label": {"it": label, "en": label_en},
                    "words": {"it": {norm(w) for w in (label, *it_words)},
                              "en": {norm(w) for w in (label_en, *words_en.split(","))}},
                    "prompts": prompts})
    return out


CONCEPTS: list[dict] = _parse()
BY_KEY = {c["key"]: c for c in CONCEPTS if not c["hidden"]}
# per lingua: parola o espressione cercata -> categoria
WORDS: dict[str, dict[str, str]] = {code: {} for code in i18n.LANGS}
for _c in BY_KEY.values():
    for _code, _words in _c["words"].items():
        for _w in _words:
            WORDS[_code].setdefault(_w, _c["key"])


def find(text: str) -> str | None:
    """Categoria per una parola cercata: prima nella lingua dell'app, poi nell'altra ("camera" è una stanza in italiano)."""
    return next((WORDS[code][text] for code in sorted(WORDS, key=lambda c: c != i18n.lang()) if text in WORDS[code]), None)


def describe(key: str) -> dict:
    """Etichetta e gruppo di una categoria, nella lingua dell'app."""
    c = BY_KEY[key]
    return {"key": key, "label": c["label"][i18n.lang()], "group": i18n.t(c["group"])}
