# Sentinel Blu – Scheda di progetto

> Versione Markdown della Scheda di progetto. Il PDF originale non è incluso nel repository. Il progetto si chiama "Sentinel Blu" (il PDF originale riporta "Sentinel Blue").

Il digital twin scientifico dell'ecosistema marino. Prototipo sul Golfo di Trieste. Il cliente è l'ecosistema.

## 1. Problema

La conoscenza scientifica sul mare è enorme ma frammentata. Migliaia di articoli, studi sulle diete, modelli ecologici, serie storiche e banche dati descrivono singole specie e singole relazioni: chi mangia chi, quanto, con quale temperatura o ossigeno. Collegare ed elaborare tutte queste nozioni in un quadro complessivo dell'ecosistema supera la capacità cognitiva umana. Per questo l'ecosistema viene normalmente studiato una specie o una variabile alla volta, e non come sistema vivo e interconnesso.

Mancano inoltre studi di sensibilità che mostrino come l'intera rete risponda alle variazioni dei parametri ambientali come temperatura, ossigeno, salinità e vento. Domande come "cosa succede alla pesca dello sgombro se un aumento della temperatura marina causa una moria delle cozze?" oggi non hanno una risposta operativa, anche se da esse dipendono pesca, acquacoltura ed equilibrio dell'ecosistema.

## 2. Soluzione

Sentinel Blu usa l'intelligenza artificiale per elaborare la conoscenza scientifica. Estrae dalle fonti le relazioni tra specie, e tra specie e ambiente, le pesa, ne valuta l'affidabilità e le traduce in un modello digitale dell'intera rete trofica. Il modello è alimentato da dati ambientali e serve a simulare scenari critici.

- Il prototipo sul Golfo di Trieste: da 7 studi scientifici e da banche dati di diete e tratti biologici sono state ricavate 119 relazioni pesate e documentate. Ne risulta una rete di 70 compartimenti (dai nutrienti al plancton, dal benthos ai pesci e ai delfini) con 137 collegamenti, ognuno con fonte e livello di affidabilità. Le condizioni ambientali vengono da 26 prodotti Copernicus Marine e da ERA5; le serie biologiche OGS e OBIS forniscono i valori di riferimento.
- Un motore di simulazione propaga sulla rete gli effetti di un evento, come carenza di ossigeno, riscaldamento o sovrapesca di una specie restituendo previsioni con probabilità.
- Due servizi dimostrativi: allerta per l'acquacoltura e simulazione per istituzioni e policy makers. Funziona su un Raspberry Pi 5.

## 3. Ruolo dell'intelligenza artificiale

- Nel prototipo: strumenti di IA hanno estratto, mappato e verificato le relazioni trofiche da letteratura e banche dati, in 119 pesi documentati. Hanno anche integrato dati eterogenei e costruito il motore di simulazione, con revisioni incrociate documentate. L'incertezza è stimata con 500 varianti del modello.
- Nella visione: il modello elabora un flusso continuo di dati fisici, chimici, immagini e DNA ambientale. Ne ricava relazioni latenti non ancora descritte, aggiorna lo stock assessment con il riconoscimento di immagini e si valida da solo confrontandosi con i dati reali.

## 4. Impatto sulla sostenibilità

- Ecosistema e pesca: si vede in anticipo quando una pressione rischia di far collassare specie chiave. Questo permette un fermo pesca dinamico specifico per specie o tecnica di cattura, e aree marine protette con zone adattive.
- Acquacoltura: allerta personalizzata che dà continuità all'attività nel rispetto dei vincoli ambientali e sanitari.
- Conoscenza come bene comune: i dati pubblici oggi dispersi diventano un unico strumento di decisione.

## 5. Prossimi passi

1. Pilota di 12 mesi: raccogliere e consolidare i dataset e la conoscenza scientifica, sviluppare, validare ed espandere numericamente il modello statistico-matematico, e verificare l'interesse di enti paganti.
2. Dati live: reti di sensori, boe e Copernicus in tempo reale.
3. Più dinamiche nella rete: effetti "dall'alto" (predatori → prede) e scoperta di relazioni latenti.
4. Scale-up: infrastruttura, database e team, per arrivare a enti pubblici, acquacoltura, autorità portuali e industrie costiere.

## Nota sul repository

Il Regolamento Barcolana non è pubblicato in questo repository.
