# Sera Indicator

## Précision en direct et alertes (2026-12-01)

- **Filtre anti-dérive** : un signal du moteur général à contre-sens de la dérive (Crash/PainX en SELL, Boom/GainX en BUY)
  passe en ATTENDRE. Mesure en direct : 91 signaux de ce type, tous à contre-sens, −0,65 R en moyenne.
- **Filtre de preuve en direct** (`scripts/adaptive_evidence.py` v1.1) : chaque BUY/SELL est suivi jusqu'au SL / TP / expiration ;
  les répétitions d'un même signal forment un seul épisode. Une famille × sens × mode qui perd nettement
  (≥ 12 épisodes, ≤ −0,25 R, t ≤ −2) est suspendue, puis rouverte dès que les résultats remontent. Tableau dans l'onglet
  « Stratégie mesurée » (`data/live-precision.json`). Les EA reçoivent le blocage via `precision_gate` (aucune version d'EA changée).
- **Alertes** Telegram + Gmail : signaux Swing haute conviction **et** signaux Drift Playbook en mode précision.
  Secrets GitHub à ajouter (Settings → Secrets and variables → Actions) : `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`,
  `GMAIL_ALERT_FROM`, `GMAIL_APP_PASSWORD`, `GMAIL_ALERT_TO`. Vérifier avec le workflow « Sera Test Alerts ».

## Kit MT5 — un robot et un indicateur par plateforme

| Plateforme | Robot Swing (trade automatique) | Indicateur graphique |
|---|---|---|
| **Deriv** | `mt5/Sera_EA_Swing_Intelligent_Deriv_v2.70.mq5` — lit les signaux publiés par l'application (`data/ea-signals.json`) | `mt5/Sera_Indicator_Deriv_v1.00.mq5` — reconnaît Boom, Crash, Volatility, Step, Jump, Range Break, Drift Switch, DEX, Bull/Bear Market… |
| **Weltrade** | `mt5/Sera_EA_Swing_Intelligent_Weltrade_v2.55.mq5` — analyse dans MT5 et publie sur l'onglet Weltrade de l'application | `mt5/Sera_Indicator_Weltrade_v1.00.mq5` — reconnaît PainX, GainX, FlipX, SwitchX, BreakX, TrendX, PlusX, FiboX, QuadX, FX Vol, SFX Vol |

Les deux indicateurs (v1.00) partent de Sera SMC Vault 6.5 : structure BOS/CHoCH/MSS, Order Blocks et FVG notés, zones, kill zones, setup détaillé multi-timeframe, swing signalé, alertes push et email. Non compilés ni testés dans MT5 ici : compiler dans MetaEditor et essayer en démo d'abord. Un score n'est pas une probabilité de gain.
Le scalping (`Sera_EA_Scalping_Intelligent`) reste un outil séparé.

Sera Indicator est un système d’aide à la décision pour les indices synthétiques Deriv et 27 paires Forex. Le Day trading utilise M15/H1. Le Swing haute conviction utilise H1/H4 avec un filtre macro D1 et deux cycles de confirmation.

## Onglet Crypto — Swing H1/H4/D1 (2026-11-06)
- Onglet **Crypto** (à côté de Deriv | Weltrade | Forex All) : cryptos Deriv (`cry*`, découvertes via `active_symbols`) analysées dans le navigateur avec `crypto-engine.js` (bougies H1/H4/D1 du WebSocket public).
- Règle **stricte** (défaut) : H1, H4 et D1 dans le même sens (EMA 20/50 + structure + ADX), entrée sur repli H1 (RSI), stop derrière le dernier creux/sommet, objectifs 1R/2R/3R. Règle **souple** : H4 et D1 alignés.
- **Binance** : bouton « Binance » dans l'onglet (12 paires USDT : BTC, ETH, BNB, SOL, XRP, ADA, DOGE, AVAX, LINK, LTC, DOT, TRX) ; bougies publiques `data-api.binance.vision` (sans clé), même moteur et mêmes réserves ; repli `data/binance-signals.json`. Analyse seulement : aucun ordre Binance n'est passé.
- Côté serveur : `scripts/update-crypto.mjs` + workflow `update-crypto.yml` (toutes les heures) écrivent `data/crypto-signals.json` (repli si le flux direct échoue). Indépendant du moteur principal : une erreur ne touche pas les autres signaux.
- **Mesure** (`node research/crypto_backtest.cjs deriv-real-history.json.gz strict|soft`) : ETH/USD, ~1 an, avant frais — stricte : 62 trades, 50 % gagnants, −0,06 R/trade ; souple : 96 trades, 52 %, +0,01 R/trade. **Aucun avantage démontré** (un seul actif exploitable ; BTC n'a que 1000 bougies H1). Le score est un score moteur non calibré.

## Fonctionnement

- Les bougies Deriv M15, H1 et D1 sont récupérées depuis le WebSocket public Deriv; H4 est consolidé à partir de H1.
- Les 27 paires Forex cochées sont analysées en H1, H4 et D1 à partir de bougies publiques Yahoo Finance. Ces prix sont indicatifs et doivent être confirmés sur le symbole `-STD` du broker avant exécution.
- Sera Autonomous Engine v4.0 analyse tendance, régime de marché, momentum, structure, liquidité, retest, ATR, ADX/DMI, mémoire de tendance, épuisement et risque de spike.
- Les modèles ouverts XGBoost, LightGBM, Chronos-2 et TimesFM fournissent des confirmations complémentaires.
- Le moteur autonome peut confirmer seul BUY/SELL. En Swing, il exige notamment H1/H4/D1 alignés, un score minimal de 84/100, 72 % de consensus, 80 % des conditions et deux cycles cohérents.
- Le résultat final reste BUY, SELL ou ATTENDRE. Aucun score ne garantit un gain.

### Paires Forex suivies

`USDBRL-STD`, `USDCAD-STD`, `USDCHF-STD`, `USDCLP-STD`, `USDCNH-STD`, `USDCOP-STD`, `USDCZK-STD`, `USDDKK-STD`, `USDHUF-STD`, `USDIDR-STD`, `USDINR-STD`, `USDJPY-STD`, `USDKRW-STD`, `USDMXN-STD`, `USDNOK-STD`, `USDPLN-STD`, `USDSEK-STD`, `USDSGD-STD`, `USDTHB-STD`, `USDTRY-STD`, `USDTWD-STD`, `USDZAR-STD`, `USDILS-STD`, `AUDUSD-STD`, `EURUSD-STD`, `GBPUSD-STD` et `NZDUSD-STD`.

## Exécution MT5 — Sera EA Swing Intelligent Deriv v2.70

Le dossier `mt5/` contient `Sera_EA_Swing_Intelligent_Deriv_v2.70.mq5` (et une copie identique, `Sera_Swing_Executor.mq5`) et `Sera_EA_Swing_Intelligent_Weltrade_v2.55.mq5`.

**Nom des fichiers** : la version fait partie du nom (`…_Deriv_vX.YY.mq5`, `…_Weltrade_vX.YY.mq5`). À chaque amélioration, le fichier est renommé avec la nouvelle version ; `scripts/ea_files.py` vérifie que la version du nom, celle du code (`#property version`) et le lien de téléchargement de l’application correspondent.

L’EA prend **automatiquement** les Swing publiés par le moteur : ordre au marché sur `EXECUTE_NOW`, ordre limite dans la zone d’entrée sur `WAIT_RETRACE`, puis gestion TP1–TP5.

**Compte réel autorisé** : `AllowRealAccount = true` (choix du propriétaire). L’EA trade sur le compte MT5 connecté, réel ou démo. Pour bloquer le réel, passer ce paramètre à `false` dans les entrées de l’EA.

Pour l’activer dans MT5 : *Outils → Options → Expert Advisors* → autoriser WebRequest pour `https://serakatsuva.github.io`, attacher l’EA sur **un seul** graphique et activer **Algo Trading**.

### Nouveautés v1.90

- **Signaux frais uniquement** : `MaximumSignalAgeMinutes = 20` (le moteur publie en continu), et chaque marché dont la dernière bougie est trop ancienne est ignoré (`freshness_gate`).
- **Confirmation sur les données du broker** (`UseBrokerConfirmation`) : avant toute entrée, les EMA20/EMA50 H1 et H4 calculées sur les bougies du broker doivent aller dans le sens du signal. Sinon l’entrée est reportée au cycle suivant.
- **Sortie intelligente** : fermeture si le serveur inverse le signal de ce setup (`CloseOnSignalReversal`) ou si la position dépasse la durée maximale (`MaximumSwingHoldingHours = 240`, `MaximumDayHoldingHours = 48`).
- **Pas de nouvelle entrée Forex/CFD du vendredi 19:00 UTC au dimanche 22:00 UTC** (`AvoidForexWeekendGap`), pour éviter les gaps du week-end. Les indices synthétiques (24/7) ne sont pas concernés.
- **Symboles Forex reconnus chez tous les brokers** : `EUR/USD`, `EURUSD-STD`, `EURUSD`, `EURUSD.m`, `frxEURUSD`…
- Profils de risque synthétiques étendus (DEX, Drift Switch, VolSwitch, Baskets).
- `TradeDaySignals = true` (activé par défaut depuis v2.31) : l’EA prend aussi les signaux Day M15/H1, avec une durée maximale de 48 h par position.

### v2.70 (Deriv) / v2.55 (Weltrade) — protections renforcées et fiabilité mesurée
Tout ce qui suit ne fait que **réduire** le risque ; rien n'augmente les lots.
- **Stop de la semaine** (les deux EA) : `MaximumWeeklyLossPercent = 6` — pause si la perte nette depuis lundi dépasse 6 % de la balance (0 = désactivé).
- **Risque réduit après une perte** (les deux EA) : `LossRiskFactor = 0.50` — après une perte, le risque par trade est ramené à `RiskPercent × 0,5` (avant : × 0,75).
- **Portail de précision** (Deriv, flux serveur) : `RespectPrecisionGate = true` refuse les marchés neutralisés par la mesure (Bull/Bear Market, moteur générique) ;
  `BlockNegativeMeasuredEdge = true` refuse un marché dont le R moyen mesuré est négatif sur au moins `MeasuredEdgeMinSamples = 30` cas.
  `data/ea-signals.json` porte maintenant `precision_blocked`, `precision_reason`, `measured_n`, `measured_win_pct`, `measured_avg_r`.
- **Tableau de bord** : ligne « FIABILITE MESUREE » par marché, ligne « Protection » (perte de la semaine, risque après perte), motif « REFUSE : … ».
- **E-mails de signal** : ajoutent la fiabilité mesurée (ou « non mesurée ») et rappellent qu'un score n'est pas une probabilité.
- Non testé dans MT5 ici (pas de compilateur) : à compiler et à essayer en démo d'abord.

### Indicateur Sera SMC Zones v1.10 — structure du marché
- **HH / HL / LH / LL** sur chaque sommet / creux (3 bougies de chaque côté, `StructureStrength`).
- **BOS** (cassure dans le sens de la tendance) et **CHoCH** (changement de tendance), avec la ligne pointillée du niveau cassé.
- **Zones de demande** (bleu : dernière bougie baissière avant une cassure haussière) et **d'offre** (gris : dernière bougie
  haussière avant une cassure baissière), affichées tant qu'aucune clôture ne les traverse (4 de chaque côté, `OrderBlocksMax`).
- **Cadre en haut à droite** : signal Sera de la dernière bougie clôturée avec entrée, stop loss, TP1, TP3 et leurs lignes ;
  sinon « Pas de signal maintenant » et l'âge du dernier signal ; sur Volatility / Forex : « Pas d'avantage mesuré ».
- Marques « $ » de balayage limitées aux 120 dernières bougies. Les flèches BUY/SELL restent celles de la stratégie mesurée
  (identiques au moteur en ligne, `scripts/qa_indicator.py`). La structure SMC est une lecture du graphique : mesurée seule,
  elle ne donne pas d'avantage (voir « Recherche SMC »).

### v2.69 (Deriv) / v2.54 (Weltrade) — indicateur Sera SMC Zones sur le graphique ouvert
- Nouvel indicateur `mt5/Sera_SMC_Zones.mq5` : zones **Premium / Équilibre / Discount** du dernier swing (60 bougies),
  **Strong / Weak High-Low**, marques « $ balayage » (liquidité prise), ligne de tendance bleue (monte) / orange (baisse),
  flèches **BUY Sera / SELL Sera** = signaux de la stratégie mesurée (sens de la dérive + balayage), identiques au moteur en ligne
  (`scripts/qa_indicator.py`). Aucune flèche sur les marchés sans avantage mesuré (Volatility, Forex…).
- Le bouton **Ouvrir** des deux EA ouvre le graphique avec l'entrée / SL / TP **et** cet indicateur
  (`OpenChartWithIndicator = true`, `ChartIndicatorName = "Sera_SMC_Zones"`).
- Installation : copier `Sera_SMC_Zones.mq5` dans `MQL5\Indicators`, l'ouvrir dans MetaEditor et compiler (F7).

### Recherche SMC sur les vrais marchés (1er novembre 2026)
Historique : `scripts/fetch-history.mjs --set real` (Deriv + Yahoo Finance pour compléter le H1) — 29 paires Forex (≈ 2 ans H1),
or / argent / platine / palladium, 12 indices boursiers, BTC / ETH ; M15 ≈ 2 mois. Scripts : `research/smc_model_real.py`, `research/strategies_real.py`.

| Marché | Modèle SMC complet, 1 R (apprentissage / test) | Après spread |
|---|---|---|
| Forex | 53 % / 54 % gagnants, +0,06 / +0,09 R | ≈ 0 avec 0,8 point de base, négatif dès 1,5 (risque médian 19 points de base) |
| Métaux | 50 % / 47 %, 0,00 / −0,06 R | négatif |
| Indices boursiers | 43 % / 45 %, −0,15 / −0,09 R | négatif |
| Crypto | 42 % / 62 % (très peu de trades) | non concluant |

Killzones (Londres, New York, Asie) et M15 : pas mieux. Tendance + repli, balayage seul, RSI : ≈ 0 avant coûts.
Conclusion : aucun avantage SMC exploitable après coûts sur ces marchés ; rien n'est ajouté aux robots.

### Recherche SMC (1er novembre 2026) — ce qui a été mesuré
- `research/smc_model.py` : modèle SMC complet seul — balayage de liquidité → CHoCH → entrée limite à 50 % de la jambe (zone FVG / OB),
  stop sous la mèche, objectifs 0,5 R / 1 R / 2 R / liquidité opposée — sur toutes les familles Deriv, H1 (1 an) et M15 (62 jours).
  Une fois la bougie d'entrée comptée honnêtement (stop seulement sur cette bougie), le résultat est celui du hasard :
  ~65 % à 0,5 R, ~50 % à 1 R, moyenne proche de 0 R. Il n'est donc pas ajouté aux robots.
- `research/smc_stop.mjs` : stop SMC sous la mèche du balayage au lieu du stop ATR dans la stratégie « dérive » : moins bon (TP1 65-74 %).
- Ce qui reste dans les robots : la stratégie « sens de la dérive » + le **balayage de liquidité** (mode précision), seul élément SMC
  qui améliore la période d'apprentissage et la période de test.

### v2.68 (Deriv) / v2.53 (Weltrade) — mode précision SMC (balayage de liquidité)
Filtres support/résistance et SMC mesurés sur la stratégie « sens de la dérive » (`research/smc_filters.mjs`, `research/sweep_robust.mjs`) :
seul le **balayage de liquidité** améliore à la fois la période d'apprentissage et la période de test, et reste stable si on change
ses réglages (1 à 5 bougies, 20 ou 30 bougies de référence). Zones S/R, FVG, order blocks et BOS : pas de gain stable, non utilisés.

| Mode précision (balayage SMC) | Trades | TP1 atteint | Perdants | Moyenne / trade |
|---|---|---|---|---|
| Bull / Bear Market | 251 | 96 % | 4 % | +0,38 R |
| Boom / Crash | 1 305 | 80,1 % | 19,9 % | +0,10 R |

Environ deux fois moins de trades que sans filtre (le total de R sur l'année est donc plus faible) mais chaque trade est meilleur.
`DriftRequireLiquiditySweep = true` par défaut dans les deux EA (mettre `false` pour plus de trades). Le moteur publie
`liquidity_sweep` pour chaque signal « dérive » ; l'app l'affiche ; l'EA Weltrade calcule le même balayage (`qa_drift_playbook.py`).

### v2.67 (Deriv) / v2.52 (Weltrade) — raison claire quand le risque bloque
- « reporté » indique maintenant le risque du trade, le risque déjà ouvert et le maximum autorisé
  (`MaximumTotalOpenRiskPercent` de l'équité). Sur un petit compte, cela montre quand le lot minimum du broker risque déjà trop.

### v2.66 (Deriv) / v2.51 (Weltrade) — compilation MT5 plus sûre
- Textes des emails écrits sans conversion `string(...)` dans une condition (syntaxe que certains compilateurs MetaEditor refusent).

### v2.65 (Deriv) / v2.50 (Weltrade) — stratégie mesurée « sens de la dérive »
Mesure sur un an d'historique réel Deriv (H1, vérifié en M15), en rejouant le code réel et la gestion de l'EA
(`scripts/backtest.mjs`, `scripts/backtest-playbook.mjs`) :
- moteur Swing H1/H4/D1 existant : 11 signaux confirmés dans l'année ; setups détectés : TP1 atteint 33 % du temps, −28,5 R au total ;
- Volatility, Step, Jump (et FX Vol / FlipX chez Weltrade) se comportent comme du hasard : aucune stratégie testée (tendance, SMC BOS/retest,
  balayage de liquidité, RSI) n'y garde d'avantage — un taux de 80-90 % n'y est possible qu'avec un TP minuscule, perdant au total ;
- **sens de la dérive** (nouveau, `scripts/drift-playbook.mjs`) : entrer seulement dans le sens où l'indice est construit pour aller,
  après un repli RSI ; TP1 = 0,3 R (50 % encaissés + point mort), TP2, TP3.

| Groupe | Trades | TP1 atteint | Trades perdants | Moyenne / trade | Mois gagnants |
|---|---|---|---|---|---|
| Bull / Bear Market | 406 | 93,8 % | 6,2 % | +0,35 R | 11 / 11 |
| Boom / Crash | 3 566 | 78,5 % | 21,5 % | +0,07 R | 11 / 12 |

Résultats passés, hors spread : ils ne garantissent pas l'avenir. Le moteur publie ces signaux dans `data/playbook-signals.json`
(mode `drift` dans le flux EA). EA Deriv v2.65 : `TradeDriftPlaybook = true` (signaux « Dérive H1 », non bloqués par le veto des modèles IA).
EA Weltrade v2.50 : même code (`DriftCompute`, identique au moteur : `scripts/qa_drift_playbook.py`) — PainX = achat, GainX = vente,
SwitchX / BreakX / TrendX selon leur régime. Les paramètres Weltrade viennent de la mesure Boom/Crash : à vérifier dans le
Testeur de stratégie MT5 sur votre compte Weltrade.

### v2.40 (Weltrade) — les 41 indices du compte dans l'app
- L'onglet Weltrade de l'app liste les 41 indices du compte (FX Vol, SFX Vol, GainX, PainX, MAX GainX/PainX, FlipX, SwitchX,
  BreakX, TrendX, PlusX, FiboX, QuadX) : carte complète dès que l'EA envoie l'analyse, sinon « en attente ».
- `AnalyseAllFamiliesForApp = true` : l'EA analyse aussi FlipX / PlusX / FiboX / QuadX pour l'app (mention « Analyse seule »),
  sans jamais les trader tant que `TradeFlipX` / `TradeProgressionX` restent à `false`.

### v2.64 (Deriv) / v2.30 (Weltrade) — signaux et trades par email
- Chaque nouveau signal BUY/SELL est envoyé **une seule fois** par email : marché, sens, horizon, confiance, entrée, stop loss, TP1-TP3
  (de nouveau si le marché repasse en ATTENDRE puis redonne un signal).
- Un email à chaque position ouverte par l'EA, et à chaque sortie avec le **résultat** (gain / perte), la balance et l'équité ;
  un email aussi en cas d'arrêt d'urgence.
- Réglages : `EnableEmailAlerts`, `EmailNewSignals`, `EmailTrades`, `EmailMaximumPerHour` (anti-spam, 20 par heure).
- À faire une fois dans MT5 : *Outils > Options > Email* — activer, serveur SMTP (Gmail : `smtp.gmail.com:465`), identifiant,
  **mot de passe d'application** (pas le mot de passe du compte), adresse d'envoi et de réception, puis *Test*.
  Le tableau de bord indique « Emails : actifs » ou ce qu'il reste à configurer.

### v2.20 (Weltrade) — onglet Weltrade et lecture vocale dans l’app
- L’EA Weltrade peut envoyer ses analyses MT5 à l’app (`data/weltrade-signals.json`) toutes les 5 minutes :
  `PublishToApp = true`, une clé GitHub *fine-grained* limitée au dépôt `serakatsuva/sera-indicator`
  (Contents : Read and write) dans `GitHubToken`, et `https://api.github.com` ajouté dans WebRequest.
  La clé reste dans MT5 ; ne partagez pas le fichier .set une fois la clé enregistrée.
- Nouvel onglet **Weltrade** dans l’app : verdict, H1/H4/D1, mini-graphique, Entrée/SL/TP1-TP3, score et raison.
  Un avertissement s’affiche si MT5 n’envoie plus rien depuis 20 minutes.
- Lecture vocale (français) : bouton **🔈 Voix** pour annoncer les nouveaux signaux Deriv et Weltrade,
  **Lire** pour écouter les signaux en cours, **🔊 Lire l’analyse** sur chaque carte et dans la fenêtre de détail Deriv.

### v2.63 (Deriv) / v2.10 (Weltrade) — position dessinée sur le graphique

Le bouton **Ouvrir** du tableau des signaux ouvre le graphique du marché et y **dessine la position** : zone rouge entrée → SL, zone verte entrée → TP3, lignes ENTRÉE (avec le sens), SL, TP1, TP2, TP3 et leurs prix. Les objets restent en place quand on change d’unité de temps (M1 à D1). Si le graphique de l’EA est lui-même sur un marché qui a un signal, la position y est dessinée aussi.

### Scalping v1.10 — GainX / PainX (sens de la dérive, lot selon les spikes)

- Nouveau type de marché **Gain/Pain** (`TradePainGainX=true`) : PainX en **BUY** seulement, GainX en **SELL** seulement (SwitchX, BreakX, TrendX, FlipX exclus).
- Spikes mesurés sur les 300 dernières bougies M1 (bougie contre la dérive > `SpikeSizeFactor` × bougie médiane) ; pas d'entrée pendant `SpikeCooldownBars` bougies après un spike.
- Lot automatique : si le plus gros spike récent touche **toutes** les positions de l'indice, la perte reste ≤ `SpikeRiskPercent` (2 %) de l'équité.
- Jusqu'à `SpikePositionsPerSymbol` (3) positions par indice, une nouvelle à chaque clôture M1 tant que les précédentes ne sont pas en perte ; SL dynamique de la v1.09.

### Scalping v1.09 — SL dynamique activé par défaut

- `LetProfitsRun=true` par défaut : objectif atteint et tendance qui continue = 70 % du gain verrouillé et SL suiveur à 1 ATR M1, au lieu de fermer tout de suite. `false` = retour à la fermeture à l'objectif.

### v2.62 (Deriv) / v2.00 (Weltrade) / Scalping v1.08 — affichage aligné sur tous les écrans

La largeur réelle des caractères est **mesurée par MT5** (`TextGetSize`, police Consolas 9 pt et réglage d’échelle de Windows) au lieu d’être supposée ; les longues lignes sont coupées **entre deux mots** et chaque morceau est placé à sa colonne exacte, proportionnellement à la taille de police. Plus de morceaux qui se chevauchent ni de trous dans les tableaux.

### v2.61 (Deriv) / v1.90 (Weltrade) — tableau des signaux en cours

En haut du tableau de bord, **SIGNAUX EN COURS** liste chaque signal BUY/SELL : marché, unité de temps (H1 Swing, M15 Day), sens, **âge** (bougies depuis l’apparition du signal), **entrée, SL, TP1, TP2, TP3**, et un bouton **Ouvrir** qui ouvre le graphique du marché dans l’unité de temps du signal. Réglages : `ShowSignalsTable`, `DashboardMaxSignals` (8).

### Scalping v1.07 — lecture des bougies et de la structure

- **Figures de bougies M1** : englobante (avalement) et bougie de rejet (marteau / étoile filante) comptent dans le score (+ dans le sens, − contre).
- **Entrée « rebond »** : dans la tendance M5, retour du prix sur l’EMA21 puis bougie de rejet ou englobante dans le sens de la tendance.
- **Structure M5** : sommets et creux montants (BUY) ou descendants (SELL) favorisés ; pas d’entrée contre la structure.
- **Obstacle** : pas d’achat juste sous le dernier sommet (ni de vente juste au-dessus du dernier creux), sauf en cassure.
- **État du marché** : pas d’entrée si l’ATR M1 est sous 50 % de sa moyenne (marché mort) ou au-dessus de 3 fois (pic).
- **Sortie** : une bougie englobante contre la position la coupe ; une bougie de rejet ou englobante contre une position en gain fait encaisser.

### Scalping v1.06 — petits gains encaissés, lot minimum

- **Objectif 0,30 $ par position** (`TakeProfitMoney`), **toujours coupé** à l’objectif (`LetProfitsRun=false`) ; SL au prix d’entrée dès **+0,15 $** (`BreakEvenMoney`).
- **Lot minimum** (`UseMinimumLotSizing=true`) : chaque position prend le lot minimum du symbole ; le lot augmente d’un lot minimum **tous les 5 $ de gain net** depuis le démarrage (`LotStepProfitMoney`, au plus 10 x), et redescend si le compte redescend. Un symbole dont le lot minimum risque plus de 3 % du compte est ignoré.

### Scalping v1.05 — actif 24h/24

Plus de pause après des pertes : `DailyLossLimitPercent=0` (pas d’arrêt après les pertes du jour), `MaximumConsecutiveLosses=0` (pas de pause après des pertes de suite), `AvoidForexRollover=false` (Forex aussi autour de minuit). La stratégie de gain de la v1.04 est inchangée. Seul reste l’arrêt d’urgence à −15 % d’équité.

### Scalping v1.04 — priorité aux gains

- **Objectif en dollars** (`TakeProfitMoney`, 0,50 $ par position) ou **+1 R**, le premier atteint : la position est **encaissée**. Si la tendance continue (`LetProfitsRun`), elle reste ouverte mais le SL **verrouille 70 % du gain** (`LockProfitPercent`) et suit le prix : le gain ne peut plus disparaître.
- **Plus de perte après un gain** : dès **+0,20 $** (`BreakEvenMoney`) ou +0,3 R, le SL passe au **prix d’entrée + spread**.
- **Gain qui retombe** : si la position rend 40 % de son meilleur gain (`GiveBackPercent`), elle est fermée en gain.
- Un retournement détecté sur une position en gain est noté « gain encaissé ». Test : `qa_ea_scalping.py` (scénario *be*) vérifie qu’une position passée à +0,30 $ puis prise dans une chute brutale sort à 0 ou en gain.

### Scalping v1.03 — filtre de spread adapté aux indices (1s)

Le spread est comparé à la **distance du stop loss** (il ne doit pas coûter plus de 25 % du risque, `MaximumSpreadRiskPercent`) au lieu de l’ATR d’une seule bougie M1. Les indices Volatility (1s) de Deriv, dont le spread fixe valait 30–35 % de l’ATR M1, étaient tous refusés alors que leurs signaux étaient les meilleurs.

### Scalping v1.02 — plus actif, comme un scalpeur

- **Entrée pendant la bougie** (`EnterIntraBar`) : dès que le prix casse le haut (BUY) ou le bas (SELL) de la dernière bougie M1 clôturée, au-delà de l’EMA9 et dans le sens de la tendance M5, l’EA entre sans attendre la clôture (une entrée maximum par bougie et par symbole).
- **M15** (`RequireM15Trend=false`) : la tendance M15 ne doit plus qu’être **non contraire** (neutre accepté). **Score minimum 60** (70 avant).
- Le tableau et le journal indiquent le déclencheur : « cloture » ou « cassure ».

### v2.60 (Deriv) / v1.80 (Weltrade) / Scalping v1.01 — tableau de bord lisible en entier

- MT5 coupe le texte d’un label à 63 caractères : les colonnes de droite (score, état, raison) disparaissaient. Chaque ligne est maintenant écrite en morceaux de 60 caractères placés côte à côte, adaptés à la résolution de l’écran. Les lignes vides n’affichent plus « Label ».
- Scalping v1.01 : sur un petit compte, le lot minimum est accepté tant que son risque reste sous `MinimumLotMaxRiskPercent` (3 % de l’équité) ; sinon la raison est affichée (« lot min. risque 163 % (max 3 %) ») et écrite une fois dans l’onglet Experts, comme toute entrée prête mais refusée.

### v2.59 (Deriv) / v1.70 (Weltrade) — un seul EA Sera par compte, raisons claires

- **Détection d’un autre EA Sera** : chaque graphique signale sa présence ; le tableau de bord affiche en rouge « ATTENTION : 1 autre(s) EA Sera actif(s) sur ce compte ». L’EA Deriv détecte aussi un ancien EA qui réécrit la mémoire Sera de MT5 (variables globales) : il répète alors les alertes et peut marquer un signal comme « déjà tradé », ce qui empêche l’entrée.
- **Alertes** : une alerte n’est plus répétée toutes les 30 s, même si un autre EA modifie la mémoire.
- **Journal** : un signal prêt (EXECUTE_NOW ou entrée rapide) qui n’ouvre pas de position écrit **une fois** la raison dans l’onglet Experts : « AUD Basket SELL pret mais non execute - … ».

### v2.58 (Deriv) — veto IA réservé aux signaux moins sûrs

- Le veto des modèles IA ne bloque plus que les signaux de confiance **inférieure à 90 %** (`ModelVetoBelowConfidence`, 100 = veto toujours actif). Sur la journée du 29/10, les signaux Day en attente de confirmation à 92–96 % étaient presque tous bloqués par des modèles à 100 % dans l’autre sens.
- Correction du tableau de bord : une ligne rouge « Signaux : … » s’affichait à tort sous la ligne verte quand tout allait bien (depuis v2.56).

### v2.57 (Deriv) / v1.60 (Weltrade) — ordre limite pendant l’attente, annulé avant exécution si risque

- **Ordre limite pendant la confirmation** (`PendingWhileConfirming`) : un signal BUY/SELL confirmé qui attend sa confirmation (`WAIT_CONFIRMATION`) a déjà son BUY LIMIT / SELL LIMIT dans la zone d’entrée (EMA20), au lieu d’attendre sans ordre. Les signaux assez forts pour l’entrée rapide entrent toujours au marché.
- **Annulation avant exécution** (`CancelPendingOnRisk`) : l’ordre limite est supprimé **avant d’être déclenché** dès qu’un risque de changement apparaît — signal disparu ou inversé, risque de spike/retournement, modèles IA contre le signal, confiance ou conditions sous le minimum, tendance H4 du broker retournée, fermeture du week-end (Deriv) ; H1/H4 qui se retournent (Weltrade). Deriv : sans signaux frais depuis 30 min (`CancelPendingWhenFeedStaleMinutes`), les ordres limites sont annulés.
- Le journal n’écrit plus « pending globaux controles » toutes les 30 s : seulement quand des ordres sont réellement annulés.
- Versions : `scripts/bump_ea_version.py` change la version du fichier et des textes affichés, sans toucher aux commentaires historiques.

### v2.56 (Deriv) — source de secours bloquée : un seul message

Si `https://raw.githubusercontent.com` n’est pas autorisée dans WebRequest, l’EA continue avec le site et l’écrit **une seule fois** dans l’onglet Experts ; le tableau de bord affiche l’adresse à ajouter.

### v2.55 (Deriv) — journal plus propre

Le veto des modèles IA (`UseOpenSourceModelGuard`) ne s’applique qu’aux vrais signaux BUY/SELL et n’est écrit qu’une fois par signal dans l’onglet Experts. Avant, il s’affichait toutes les 30 s pour des marchés sans signal (« ... contre ATTENDRE »), sans effet sur les trades.

### v2.54 (Deriv) / v1.50 (Weltrade) — pages de marchés, sans défilement

MT5 ne fait pas défiler les objets d’un graphique : tout ce qui dépasse le bas de l’écran est invisible. La liste **Positions possibles** s’adapte donc à la hauteur du graphique et se lit **par pages** : boutons **<** et **>** pour changer de page, **+** et **−** pour le nombre de lignes par page. Le titre indique « page 2/10 (12 par page) ».

### v2.53 (Deriv) / v1.40 (Weltrade) — boutons + et − sur le tableau

Le tableau **Positions possibles** a deux boutons : **+** affiche 5 marchés de plus, **−** en affiche 5 de moins (jusqu’à replier la liste). Le choix est mémorisé dans MT5. L’EA Deriv liste maintenant **tous les marchés analysés** (≈ 115), les plus avancés d’abord, avec ce qu’il leur manque ; l’EA Weltrade liste tous ses indices. Valeur de départ : `DashboardMaxSetups`.

### v2.52 (Deriv) / v1.30 (Weltrade) — réglages plus souples et entrée rapide

- **Entrée rapide** (`EnableFastEntry`) : un signal BUY/SELL confirmé, très confiant (`FastEntryMinimumConfidence` = 85) et dont le prix n’est pas étendu (état `WAIT_CONFIRMATION`, score d’exécution ≥ `FastEntryMinimumExecutionScore` = 72) entre **au marché tout de suite**, sans attendre `EXECUTE_NOW`. Tous les autres contrôles restent : modèles IA, spread, distance à l’entrée, stops broker, marge, risque total, une position par marché. Deriv : Day seulement par défaut (`FastEntrySwing=false`, le Swing garde la confirmation sur 2 bougies). Weltrade : le signal exige déjà 2 bougies H1 confirmées.
- **Deriv, seuils assouplis** : confiance 70 (75 avant), conditions 75 % (80), score d’exécution 72 (78), ordres limites : score 68 (72) et conditions 75 % (80).
- **Deriv, confirmation broker** (`BrokerConfirmationH4Only=true`) : seule la tendance H4 du broker doit aller dans le sens du signal ; le H1 peut être en repli.
- Weltrade : le moteur d’analyse ne change pas (il reste identique au moteur du site).

### v1.20 (Weltrade) — même tableau de bord que Deriv

L’EA Weltrade affiche maintenant le tableau de bord graphique de Deriv : état du bot, analyse dans MT5 (sans internet), **ordres et positions Sera** avec barre de certitude, **positions possibles** (indices les plus avancés, ce qu’il manque, score / 84) et le **détail des 12 contrôles** de l’indice suivi (tendance H1/H4/D1, qualité, confirmation H4/D1, setup, structure, risque, 2 bougies, score/consensus/conditions, exécution, capacité, spread et stops, marge et risque) avec la **DÉCISION** prise. La logique de trading et le moteur d’analyse ne changent pas.

**Règle de mise à jour** : les deux EA partagent leurs modules (risque, ordres, gestion TP1–TP5, coupure, arrêt d’urgence, tableau de bord). La QA (`scripts/qa_ea.py`) échoue si un module partagé est modifié dans un seul des deux EA : chaque amélioration est appliquée aux deux, avec une nouvelle version pour chacun. La v2.51 (deux sources de signaux) ne concerne que Deriv : l’EA Weltrade calcule ses signaux lui-même dans MT5.

### v2.51 (Deriv) — signaux toujours à jour (deux sources)

L’EA lit le site GitHub Pages ; si les signaux reçus ont plus de 8 minutes (`SwitchSourceAfterMinutes`), il lit aussi le fichier directement sur GitHub (`raw.githubusercontent.com`) et garde le plus récent. Le tableau de bord indique la source utilisée. Le moteur redéploie désormais le site après chaque analyse. **Dans MT5, autorisez les deux adresses dans WebRequest** : `https://serakatsuva.github.io` et `https://raw.githubusercontent.com`.

### v2.50 (Deriv) — ordres, positions possibles et barres de certitude

Le tableau de bord affiche maintenant :

- **Ordres et positions Sera** : chaque Buy Limit / Sell Limit et chaque position ouverte, avec entrée, SL, TP, lot, distance du prix à l’entrée (ordres limites) ou résultat et « SL sécurisé » (positions), et une **barre de certitude** (confiance du signal). Les ordres d’un autre EA ou manuels sont signalés en rouge.
- **Positions possibles** : les signaux et setups qui n’ont pas encore d’ordre, du plus avancé au moins avancé, avec horizon, sens, état, conditions, ce qu’il manque, **score du moteur / seuil** (84 en Swing, 76 en Day) et une barre d’avancement (le plus faible entre score/seuil et conditions/80 %).
- puis le détail des 11 contrôles du signal suivi (`ShowEntryChecks`).

Nombre de lignes : `DashboardMaxOrders`, `DashboardMaxSetups`. Le flux `ea-signals.json` publie désormais `engine_score` et `engine_minimum_score`.

**Fichiers .set** : `mt5/Sera_EA_Swing_Intelligent_Deriv_v2.70.set` et `mt5/Sera_EA_Swing_Intelligent_Weltrade_v2.55.set` contiennent les réglages par défaut de chaque version. Dans MT5 : clic droit sur l’EA > *Propriétés* > onglet *Paramètres* > *Charger*. Ils sont générés depuis le code par `scripts/build_ea_set.py` et la QA vérifie qu’ils sont à jour.

### v2.40 (Deriv) — tableau de bord sur le graphique

Un tableau s’affiche en haut à gauche du graphique (`ShowDashboard`, position `DashboardX` / `DashboardY`) :

- **état du bot** : actif ou en pause (Algo Trading, compte réel / démo, protection du compte) ;
- **signaux** : âge du dernier flux, nombre de marchés analysés, de setups et de signaux ; en cas d’erreur 4014, la marche à suivre pour autoriser WebRequest ;
- **compte** : balance, équité, positions ouvertes, risque ouvert par rapport au plafond ;
- **signal suivi** : marché, horizon (Swing ou Day), sens, état, confiance, conditions, score, puis les **11 contrôles** faits avant d’entrer (signal frais, confiance, conditions, état d’exécution, consensus IA, symbole, week-end, capacité, spread et prix d’entrée, tendance H1/H4 du broker, marge et risque total), chacun marqué `[OK]`, `[NON]` ou `[ - ]` (non évalué) ;
- **décision** : position ouverte, ordre limite en place, ou raison exacte de l’attente ;
- les autres signaux en cours avec leur décision.

**Correction** : depuis que les signaux Day sont pris, un même indice a une ligne Swing et une ligne Day. La ligne Swing annulait l’ordre limite placé par la ligne Day à chaque cycle. Chaque ordre limite mémorise maintenant le setup qui l’a placé (`SERA_PENDOWNER_`), et seul ce setup peut l’annuler.

**Test** : `scripts/qa_ea_dashboard.py` compile l’EA en C++ avec un simulateur MT5 (`tests/mql/mt5sim.h`) et exécute réellement sa boucle de décision et son tableau de bord sur `data/ea-signals.json` : ordres limites conservés d’un cycle à l’autre, position au marché sur `EXECUTE_NOW`, affichage de l’erreur 4014.

### v2.30 (Deriv) / v1.10 (Weltrade) — lots et positions selon la balance

- **Lot proportionnel à la balance** : chaque trade risque `RiskPercent` (0,5 %) de l’équité jusqu’au SL. Plus de plafond fixe de 1 USD (`MaximumLossUSD = 0`) ni de lot maximum de 0,05 (`MaximumLot = 0` → limite du broker).
- **Lot minimum** : si le lot calculé est inférieur au minimum du broker, l’EA prend le lot minimum (`UseMinimumLotWhenRiskTooSmall`) au lieu d’ignorer le signal.
- **Pas de plafond de positions** (`MaximumOpenPositionsCap = 0`) : une position par marché ayant un signal, sans limite de nombre ni de trades par jour.
- Seul garde-fou conservé : le **risque total ouvert** (somme des pertes possibles jusqu’aux SL) reste sous `MaximumTotalOpenRiskPercent` = 10 % de l’équité, avec la marge libre et l’arrêt d’urgence.

### v2.20 — robustesse

- **Flux dédié à l’EA** : `data/ea-signals.json` (~60 Ko au lieu de 2,5 Mo), publié à chaque cycle avec uniquement les champs lus par l’EA, sans valeur `null`. L’EA bascule sur `signals.json` si ce flux est indisponible. Un test (`scripts/qa_ea_parser.py`) rejoue les fonctions de lecture JSON de l’EA sur les deux flux et vérifie chaque valeur lue.
- **Gestion des positions indépendante des signaux** : point mort, verrouillage des gains, sortie partielle et durée maximale continuent à chaque cycle de 30 s, même si les signaux arrivent en retard.
- **Positions issues d’ordres limites gérées** : leurs niveaux TP1–TP5 sont désormais enregistrés (ils ne l’étaient pas avant).
- **Sortie partielle à TP1** : 50 % de la position encaissés (`PartialCloseAtTP1Percent`), le reste continue avec le SL au point mort.
- **Arrêt d’urgence** : si l’équité chute de 15 % sous la balance (`EmergencyEquityStopPercent`), toutes les positions Sera sont fermées et les ordres en attente annulés.
- Message clair dans l’onglet *Experts* si l’URL n’est pas autorisée dans WebRequest.

### v2.10 — les signaux décident, coupure en cas de retournement

**Nombre de positions** (`EnableBalanceScaling = true`) : l’EA prend **chaque bon signal**, une position par marché (`OnePositionPerSymbol`), jusqu’à **50 positions** (`MaximumOpenPositionsCap`). Les profits n’entrent pas dans le calcul. Le seul frein est le **risque cumulé** : la somme des pertes possibles jusqu’aux SL de toutes les positions ne dépasse pas **10 % de l’équité** (`MaximumTotalOpenRiskPercent`). Une position sécurisée au point mort compte pour 0. `BalancePerPositionUSD` (0 par défaut) permet, si on le souhaite, de limiter à 1 position par tranche de balance. Perte journalière maximale : **5 % de la balance** (`DailyLossPercentLimit`).

**Coupure en cas de retournement** (`CutOnMarketReversal = true`), vérifiée toutes les 30 secondes sur chaque position Sera :

- **données du broker** (bougies H1 clôturées après l’entrée) : croisement EMA20/EMA50 contre la position avec clôture du mauvais côté de l’EMA50, **confirmé** par une clôture H4 de l’autre côté de l’EMA20 H4 ; ou cassure du plus bas / plus haut des **24 dernières bougies H1** (`ReversalStructureBars`) ;
- **analyse serveur** : tendances H1 et H4 retournées **et** tendance H4 cassée (EMA20 passée de l’autre côté de l’EMA50) ;
- toujours actifs : verdict final inversé (`CloseOnSignalReversal`) et durée maximale (`MaximumSwingHoldingHours`).

Un simple repli dans la tendance ne déclenche pas la coupure : c’est justement là que se font les entrées en retracement.

Le haut du graphique MT5 affiche le nombre de positions ouvertes, la capacité et le risque ouvert. L’EA ouvre au plus une nouvelle position par cycle de 30 secondes.

### Garde-fous conservés

- `EnableAutomaticTrading = true`
- risque par trade : **0,50 %**
- perte maximale calculée par trade : **1 USD**
- lot maximum : **0,05**
- confiance minimale : **75 %**
- conditions autonomes minimales : **80 %**
- score d’exécution EA minimal : **78 %**; le serveur impose **84 %** aux signaux Swing haute conviction
- état requis pour l’ordre réel : **EXECUTE_NOW**
- sans mise à l’échelle (`EnableBalanceScaling = false`) : 1 position, 2 entrées par jour
- Stop Loss obligatoire
- anti-doublon persistant par setup

L’EA résout le symbole MT5 à partir du nom de marché et du code Deriv avant toute tentative d’ordre. Un BUY/SELL directionnel ne suffit plus : l’ordre réel exige aussi l’état `EXECUTE_NOW` calculé par le moteur. Si aucun symbole valide n’est trouvé, aucun ordre n’est envoyé.

GitHub Pages ne reçoit aucun identifiant MT5. L’EA s’exécute dans le terminal MT5 déjà authentifié et lit les signaux publiés dans `data/signals.json`.

## Sera EA Scalping Intelligent — Volatility, Forex et crypto

`mt5/Sera_EA_Scalping_Intelligent_v1.10.mq5` est un EA de **scalping** indépendant des signaux du site : toute l’analyse se fait **dans MT5**, sur les bougies du broker (Deriv, Weltrade ou autre). Installation : un seul graphique (n’importe lequel, M1 conseillé), Algo Trading activé, aucune adresse WebRequest nécessaire.

- **Marchés** : tous les symboles compatibles de la *Market Watch* (ou la liste `SymbolsList`) — indices **Volatility** (10 à 300, versions 1s, FX Vol / SFX Vol Weltrade), **Forex**, **crypto** (BTC, ETH, LTC, XRP, SOL…). **Boom, Crash, GainX et PainX sont exclus** ; métaux et Jump/Step désactivés par défaut.
- **Entrée** : la tendance **M15** (prix et EMA50 qui monte/descend), la tendance **M5** (EMA9/EMA21, ADX) et la **bougie M1** cloturée (corps franc au-delà de l’EMA9) doivent aller dans le même sens, avec un score ≥ 70/100 (RSI, cassure de la bougie précédente, pas d’épuisement ni de prix trop étiré). Spread ≤ 25 % de la distance du stop loss.
- **Plusieurs positions** : plusieurs symboles en même temps, et jusqu’à **3 positions par symbole** — une nouvelle position n’est ajoutée que lorsque les précédentes sont **sécurisées** (SL au prix d’entrée). Compte netting : 1 position par symbole.
- **Sortie intelligente** : à +0,6 R le SL passe au prix d’entrée ; à **+1 R** l’EA **encaisse**, sauf si la tendance continue — il reste alors avec un **SL suiveur** (1 ATR) pour prendre plusieurs gains ; si le prix rend 50 % du meilleur gain, il ferme. **Retournement** (bougie M1 franche contre + tendance M5 contre ou RSI de l’autre côté de 50) : **coupure immédiate**, en gain comme en perte. Position qui n’avance pas en 15 min : fermée.
- **Risque** : 0,30 % de l’équité par position (lot calculé sur la distance du SL), risque cumulé ≤ 10 %, pas de pause après les pertes (actif 24h/24 depuis v1.05 ; `DailyLossLimitPercent` et `MaximumConsecutiveLosses` permettent de les réactiver), **arrêt d’urgence** à −15 % d’équité (`EmergencyEquityStopPercent`, 0 = désactivé). Forex/métaux : pas d’entrée le vendredi soir / week-end (gap).
- **Tableau de bord** : état du bot, compte, résultat du jour, positions (lot, SL, résultat, R, état), marchés scannés avec tendance M15/M5, bougie M1, score et barre, dernières actions.
- **Tests** : `scripts/qa_ea_scalping.py` rejoue une séance complète dans le simulateur MT5 (filtre des marchés, entrées dans le sens de la tendance, ajouts sécurisés, SL suiveur, coupure au retournement, prise de bénéfice, compte netting, arrêt d’urgence).

## Sera EA Swing Intelligent Weltrade — indices synthétiques Weltrade

`mt5/Sera_EA_Swing_Intelligent_Weltrade_v2.55.mq5` applique le **même moteur Swing haute conviction H1/H4/D1** aux indices synthétiques Weltrade (SyntX). Weltrade ne publie pas de données publiques comme Deriv : l’analyse tourne donc **directement dans MT5**, sur les bougies du compte Weltrade, sans serveur ; depuis v2.20 il peut aussi envoyer ses analyses à l’onglet Weltrade de l’app (option `PublishToApp`).

**Indices détectés automatiquement** (ou liste manuelle dans `SymbolsList`) :

| Famille | Comportement (source : support Weltrade) | Par défaut |
|---|---|---|
| PainX / MAX PainX | monte, avec des chutes ponctuelles (≈ Crash) — un BUY est « à contre-spike » | activé |
| GainX / MAX GainX | baisse, avec des sauts ponctuels (≈ Boom) — un SELL est « à contre-spike » | activé |
| FX Vol / SFX Vol | volatilité ; SFX Vol a des spikes dans les deux sens | activé |
| SwitchX / BreakX / TrendX | changent de régime | activé |
| FlipX | pas de tendance (50 % de changement de sens par pas) | désactivé |
| PlusX / FiboX / QuadX | progressions mathématiques | désactivé |

**Fonctionnement** : à chaque nouvelle bougie H1 clôturée, l’EA analyse chaque indice sur 1 000 bougies H1, H4 et D1 (EMA, RSI/ATR/ADX de Wilder, MACD, structure, liquidité, régime), applique les mêmes 20 stratégies pondérées et les mêmes seuils que le serveur (score 84/100, consensus 72 %, 80 % des conditions, H1/H4/D1 alignés, confirmation sur 2 bougies H1), puis :
- `EXECUTE_NOW` → ordre au marché avec SL et TP3 (TP4 si score ≥ 88) ;
- `WAIT_RETRACE` → ordre limite sur l’EMA20 H1 ;
- gestion identique à Sera EA v2.20 : 50 % encaissés à TP1, SL au point mort, verrouillage TP1→TP3, coupure en cas de retournement, durée maximale, arrêt d’urgence à −15 % d’équité ;
- nombre de positions décidé par les signaux (jusqu’à 50, une par indice), sous un risque cumulé de 10 % de l’équité.

Le haut du graphique affiche les indices suivis, les meilleurs setups (score, % de conditions, confirmation 1/2 ou 2/2, état) et le risque ouvert. Numéro magique et variables globales propres (`SWX_`) : il peut tourner sur le même terminal que Sera EA sans interférence.

**Vérifications automatiques (QA GitHub)** — le MQL5 ne peut pas être compilé sur les serveurs GitHub, donc :
- `scripts/qa_mql_cpp.py` compile les deux EA en C++ contre des déclarations de l’API MT5 (`tests/mql/mt5stubs.h`) ;
- `scripts/qa_mql_static.py` vérifie parenthèses, fonctions et identifiants ;
- `scripts/qa_swx_engine.py` compile le moteur d’analyse de l’EA et le compare **valeur par valeur** au moteur serveur : indicateurs (180 valeurs), décisions sur 240 marchés simulés (2 400 valeurs) et chemin de signal BUY/SELL/ordre limite avec niveaux SL/TP (40 valeurs) ;
- les 40 modules de risque et de gestion sont repris à l’identique de Sera EA v2.20.

Avant le compte réel : compiler dans MetaEditor (F7), puis lancer un **backtest dans le testeur de stratégie MT5** sur les indices Weltrade (mode « Chaque tick basé sur les ticks réels »).

## Mode réel et risque

Le projet est désormais conçu pour fournir des décisions destinées à un usage réel et l’EA autorise le compte réel par défaut. Cela ne transforme pas les signaux en certitudes : slippage, changement de régime, spikes, latence, erreurs de symbole et mouvements rapides peuvent produire des pertes.

Les limites de risque sont conservées dans l’EA et ne doivent pas être interprétées comme une garantie de protection totale.

Aucune clé OpenAI n’est utilisée par le pipeline de génération des signaux.


## Ensemble IA open source

Sera ajoute maintenant un ensemble quantitatif open source au moteur autonome :

- **XGBoost** : classification directionnelle entraînée sur les bougies de chaque instrument à chaque cycle.
- **LightGBM** : second classifieur indépendant, entraîné sur les mêmes séries multi-marchés.
- **Chronos-2 small** : modèle de prévision de séries temporelles utilisé périodiquement sur les candidats les plus forts.
- **TimesFM 2.5 200M** : second modèle de prévision temporelle. La version 2.5 est utilisée afin de rester sur les poids Apache-2.0.

Le pipeline planifie XGBoost et LightGBM toutes les cinq minutes. Chronos-2 et TimesFM recalculent les huit meilleurs candidats toutes les quinze minutes; les prévisions conservées ne votent que si la bougie de référence est identique et si elles ont moins de vingt minutes. GitHub Actions peut retarder une exécution planifiée; l’interface indique alors le retard et neutralise les anciens signaux.
- **Qwen3-0.6B via WebLLM** : conseiller facultatif exécuté localement dans le navigateur lorsque WebGPU est disponible.

Les modèles open source ne peuvent pas transformer un `ATTENDRE` local en ordre réel ni contourner les garde-fous. Ils peuvent confirmer une direction ou mettre l’exécution en attente en cas de désaccord important.

L’EA **v1.50** applique également un garde-fou indépendant : si au moins deux modèles open source disponibles donnent un consensus opposé suffisamment fort, l’ordre `EXECUTE_NOW` est bloqué.

Les classifieurs dont la qualité de validation est insuffisante sont exclus du consensus plutôt que comptés comme des votes.


## Setup directionnel et TP1–TP5

Sera Autonomous Engine v4.0 distingue le **setup détecté** du **signal final exécutable**.

- Un setup précoce est affiché comme **SETUP BUY** (bleu) ou **SETUP SELL** (rouge).
- Lorsque la structure le permet, Sera calcule immédiatement une **Entrée projetée**, un **Stop Loss** et **TP1 à TP5**.
- Tant que le moteur n’est pas en `EXECUTE_NOW`, ces niveaux restent des projections d’analyse et l’EA ne les utilise pas pour ouvrir un ordre.
- Un BUY/SELL final doit toujours respecter les seuils de conditions, le score d’exécution, les garde-fous de risque et le consensus open source.

### EA v1.50 — gestion intelligente

L’EA v1.50 ajoute :

- protection contre une entrée trop éloignée du prix calculé ;
- contrôle du spread par rapport à la distance de risque ;
- choix dynamique de l’objectif final : TP3, TP4 ou TP5 selon la qualité du setup ;
- passage du Stop Loss au break-even après TP1 ;
- verrouillage progressif du profit : TP1 après TP2, TP2 après TP3 et TP3 après TP4 ;
- maintien du garde-fou `EXECUTE_NOW` et du veto de l’ensemble open source.

Cette gestion progressive réduit l’exposition d’un trade déjà favorable mais ne garantit ni l’atteinte des objectifs ni l’absence de perte.


## Intelligence v4.0 — Swing haute conviction

Le moteur v4.0 conserve les confirmations indépendantes et durcit le Swing :

- alignement obligatoire H1/H4/D1 ;
- score minimal 84/100 et consensus pondéré minimal 72 % ;
- au moins 80 % des conditions applicables ;
- confirmation du même biais sur deux cycles successifs (`1/2`, puis `2/2`) ;
- qualité minimale H1/H4/D1 et force ADX/DMI sur les trois horizons ;
- rejet des zones d’épuisement RSI H4/D1, des flips récents et des régimes à risque ;
- uniquement des continuations de cassure ou de pullback pour un BUY/SELL Swing final.

Les confirmations techniques comprennent aussi :

- ADX / DMI pour la force et la direction de tendance ;
- MACD histogram pour l’alignement du momentum ;
- Bollinger squeeze/release pour les changements de régime ;
- Donchian breakout pour les cassures ;
- Efficiency Ratio pour distinguer tendance propre et bruit ;
- structure HH/HL ou LH/LL ;
- pattern Engulfing dans les contextes de reversal/pullback.

Ces règles réduisent fortement le nombre de signaux et visent des mouvements plus longs, mais elles ne peuvent garantir l’absence de retournement ni un résultat positif.

## EA réel v1.60

L’EA v1.60 conserve le risque par trade et ajoute des protections de compte réel :

- perte maximale par trade : **1 USD** par défaut ;
- risque : **0,50 %** du solde, plafonné par la limite USD ;
- maximum **1 position Sera** ouverte ;
- maximum **2 entrées par jour** ;
- circuit breaker à **3 USD de perte journalière** ;
- circuit breaker à **3 % de drawdown** ;
- pause après **2 pertes consécutives** ;
- contrôle de marge libre ;
- contrôle de la distance minimale SL/TP imposée par le broker ;
- contrôle spread, prix trop éloigné de l’entrée, consensus OSS et état `EXECUTE_NOW`.

Ces valeurs sont des garde-fous de départ et ne constituent pas une garantie de performance.

## Alertes Gmail Swing

Le workflow de cinq minutes peut envoyer automatiquement un email lorsqu’un **nouveau setup Swing** apparaît ou change de statut important.

Le message contient : instrument, BUY/SELL, entrée proposée, zone d’entrée, prix de référence, SL, TP1–TP5, amplitude pips/points, durée estimée, confiance, conditions, consensus stratégies, consensus des modèles open source et score d’exécution.

Pour activer l’envoi, configurer les trois Repository Secrets suivants dans GitHub :

- `GMAIL_ALERT_FROM` : compte Gmail expéditeur ;
- `GMAIL_APP_PASSWORD` : mot de passe d’application Google, jamais le mot de passe normal du compte ;
- `GMAIL_ALERT_TO` : adresse qui reçoit les alertes.

Les secrets ne sont pas écrits dans le dépôt ni affichés dans les logs.


## Sera EA Swing Intelligent v1.70

Le robot MT5 porte désormais le nom **Sera EA Swing Intelligent**.

### Ordres Swing intelligents

- `EXECUTE_NOW` : ordre BUY/SELL au marché si tous les garde-fous passent.
- `WAIT_RETRACE` avec BUY/SELL final confirmé : l’EA peut placer un **Buy Limit** ou **Sell Limit** dans la zone d’entrée calculée.
- Les pending orders ont une expiration automatique et sont supprimés si le setup devient invalide, change de sens ou passe à `EXECUTE_NOW`.
- Un simple setup détecté sans BUY/SELL final confirmé ne suffit pas pour placer un ordre réel.

### Lot adaptatif, sans martingale

Le volume reste calculé à partir de la distance réelle entre l’entrée et le Stop Loss. Le risque de base est **0,50 %** et peut augmenter progressivement jusqu’à **0,75 % maximum** lorsque l’équité progresse par paliers et que le compte reste sain.

Le moteur peut également appliquer un petit bonus de risque après une journée bénéficiaire. À l’inverse, une perte récente ou un drawdown réduit automatiquement le risque.

Le système ne double pas le lot après une perte : **aucune martingale**. Les limites de perte par trade, drawdown journalier, pertes consécutives, marge libre et volume maximum restent actives.


## Adaptive Evidence Engine

Sera possède désormais une mémoire d’expérience persistante. À chaque cycle, le moteur :

- enregistre les BUY/SELL confirmés avec leur marché, régime, type de setup, Entry, SL et TP1–TP5 ;
- rejoue les bougies suivantes de manière conservatrice pour déterminer si le SL, le break-even ou les objectifs ont été atteints ;
- construit une performance par **marché + mode + type de setup + régime** ;
- n’utilise cette mémoire qu’après un nombre minimum d’échantillons ;
- ajuste faiblement la confiance et le score d’exécution, avec un plafonnement strict ;
- peut rétrograder un `EXECUTE_NOW` en `WAIT_CONFIRMATION` si l’historique comparable devient mauvais ;
- ne peut jamais créer un BUY/SELL, inverser la direction ou contourner les garde-fous.

Cette couche évite que Sera soit seulement un empilement d’indicateurs : il commence à mesurer ce qui fonctionne réellement dans ses propres décisions.


## Moteur v4.1 — corrections de fiabilité Swing

- **2 cycles = 2 bougies H1 clôturées distinctes.** Avant, chaque exécution de 5 minutes relisait la même bougie H1 et comptait un nouveau cycle : la confirmation `2/2` pouvait être atteinte en 5 minutes sur des données identiques. Le compteur n’avance désormais que lorsqu’une nouvelle bougie d’entrée (H1 en Swing, M15 en Day) est clôturée.
- **ADX réel (Wilder, 14).** L’ancien calcul utilisait une seule valeur DX brute, très bruitée, qui dépassait souvent 20 sans vraie tendance. RSI(14) et ATR(14) utilisent aussi le lissage de Wilder, comme MT5 et TradingView.
- **Garde-fou de fraîcheur.** Si la dernière bougie d’entrée clôturée est trop ancienne (Forex le week-end, flux interrompu), le marché reste sur `ATTENDRE` et aucun setup n’est affiché (`freshness_gate`, `candle_age_minutes`).
- **Forex H4/D1 alignés sur 22:00 UTC** (clôture New York), comme les graphiques des brokers MT5, au lieu de minuit UTC.
- **Bougies ouvertes exclues** dans tous les cas lors de l’agrégation H4/D1.
- **`mt5/Sera_Swing_Executor.mq5` corrigé** : il modifiait des paramètres `const` (erreur de compilation MQL5). Il est maintenant identique à `Sera_EA_Swing_Intelligent_Deriv.mq5` (anciennement `Sera_EA_Swing_Intelligent.mq5`), et la QA vérifie que les deux copies restent identiques.
- Les commits automatiques de `data/` ne relancent plus les tests navigateur Playwright à chaque cycle de 5 minutes.

## Graphique de position — Sera Chart Engine

Le graphique du popup d’analyse utilise désormais **TradingView Lightweight Charts** (gratuit, open source, Apache 2.0), intégré dans `vendor/` : aucun CDN, aucune clé, chargement rapide.

- jusqu’à **300 bougies**, zoom (molette ou pincement), défilement, axe du temps en heure locale ;
- **Entrée, SL, TP1–TP5** et zone d’entrée affichés sur l’axe des prix ;
- **boîtes risque / rendement** (vert vers TP3, rouge vers le SL) avec le ratio R:R, comme l’outil « Position » de TradingView ;
- **flèche BUY / SELL** sur la bougie du signal, **EMA20 / EMA50**, légende OHLC au survol ;
- choix de l’unité de temps : **H1 / H4 / D1** en Swing, **M15 / H1** en Day (Forex : H1 publié par le serveur) ;
- cadrage **Prix** (bougies seules), **Plan TP3** (par défaut) ou **Tout TP5**, et bouton ⟲ pour revenir aux dernières bougies.

Si la bibliothèque ne se charge pas, l’ancien graphique canvas reprend automatiquement la main.

### Corrections liées

- Les heures vides renvoyées par Yahoo (`null`) devenaient des bougies à **0** dans le moteur et faussaient l’ATR, les plus bas de swing et le D1 des paires Forex. Elles sont maintenant écartées.
- `liveEntryProposal` plantait sur une paire Forex avec setup détecté lorsqu’aucun prix Deriv live n’était disponible ; corrigé.

## Analyse en continu (quasi temps réel)

GitHub ne garantit pas les tâches planifiées : sur ce dépôt, le `cron` toutes les 5 minutes ne se déclenchait en pratique que toutes les 3 à 5 heures. Le workflow **Sera Autonomous Engine** relance donc lui-même le cycle suivant à la fin de chaque exécution (étape « Chain next cycle ») : une nouvelle analyse est publiée environ toutes les **6 à 10 minutes**, 24h/24. Le `cron` ne sert plus que de filet de sécurité pour relancer la chaîne si elle s’arrête.

- XGBoost et LightGBM tournent à chaque cycle ; Chronos-2 et TimesFM au plus toutes les ~14 minutes (horodatage `foundation_updated_at` dans `data/open-source-ai.json`).
- L’interface considère une analyse serveur comme exploitable pendant **20 minutes** ; les prix Deriv restent en direct par WebSocket.
- **Pause / reprise** : dans GitHub → *Settings* → *Secrets and variables* → *Actions* → *Variables*, créer `SERA_REALTIME` = `off` pour arrêter la chaîne ; supprimer la variable (puis lancer le workflow une fois via *Run workflow*) pour la relancer.

### Autres corrections

- Les indices **Volatility** étaient classés « DEX » (le mot « Index » contient « dex »), ce qui faussait le consensus de famille du moteur et les filtres de l’interface.
- Si `raw.githubusercontent.com` est injoignable, l’app utilise maintenant la copie publiée avec le site au lieu d’afficher une page vide.
- Les tests d’interface obsolètes ont été mis à jour : toute la suite Playwright passe.

## Temps réel dans l’application

- **Indices Deriv** : prix et bougies en direct (WebSocket Deriv), comme avant.
- **Forex** : l’application s’abonne aussi aux ticks Deriv des paires disponibles (`deriv_forex_symbols`, publié par le moteur à chaque cycle). Le prix de la carte passe de « SERVEUR » à « LIVE » et la bougie H1 en cours du graphique bouge tick par tick. Les paires absentes chez Deriv (souvent les exotiques) gardent le prix serveur.
- **Signaux** : relus toutes les **20 secondes** ; l’interface n’est reconstruite que lorsqu’une nouvelle analyse arrive. Une coupure réseau passagère ne fait plus disparaître la dernière analyse.
- La décision BUY/SELL reste celle du moteur serveur (cycle continu de ~5 min) ; le prix live Forex est indicatif et doit être confirmé sur MT5.

## Sera Copilot et mesure de précision (2026-11-05)

- **Copilot** (`copilot.js`, `copilot.css`) : panneau de la fenêtre de détail. Scan en 4 lignes (structure, liquidité, impulsion, momentum) sur les vraies bougies live, résumé automatique par règles (pas un LLM), carte de signal, étapes Détection → Validation → Risque → Prêt EA, bande de cotations. Il n'envoie aucun ordre.
- **Le scan n'a pas d'avantage prédictif** : 48,9 % de réussite sur 48 000 mesures (1 an d'historique, `research/scan_backtest.cjs`). Il est donc présenté comme une *lecture* descriptive, jamais comme un signal.
- **Fiabilité mesurée** : le Copilot et le texte sous l'orbe affichent la réussite réelle (`adaptive_evidence` de chaque ligne) quand au moins 12 trades résolus existent ; sinon le pourcentage est un « score moteur non calibré ».
- **Rapport de précision** : `data/precision-report.json` (rejeu du vrai moteur sur 1 an : `scripts/backtest.mjs` puis `research/analyze_events.py`). Résultat : aucun avantage solide sur le moteur générique, et la confiance affichée ne prédit pas le résultat.
- **Garde-fou mesuré** : sur Bull Market / Bear Market, le moteur générique perd (309 trades Day, −84 R, −0,27 R / trade). `scripts/adaptive_evidence.py` neutralise ses signaux (`precision_gate`) ; le Drift Playbook s'en occupe. Les EA ne sont pas modifiés : ils lisent simplement ATTENDRE.
- **Graphique** : prix actuel avec compte à rebours de la bougie sur l'axe, distance et % des boîtes stop / objectif, entrée en gris façon TradingView.

## Preset « Paliers » (lot qui monte avec le solde)

`mt5/presets/Sera_Preset_PALIERS_Deriv.set` et `Sera_Preset_PALIERS_Weltrade.set` : MT5 > clic droit sur l'EA > Propriétés > Paramètres > Charger.
Risque de base 0,50 % par trade ; chaque +25 % de croissance de l'équité ajoute +0,25 % de risque, plafonné à 2,0 %. Après une perte, le risque revient à la moitié de la base ; les paliers redescendent seuls si l'équité baisse. Les protections (risque ouvert total, perte, drawdown) restent actives. Ce mécanisme existait déjà dans les EA (`EnableAdaptiveLot`) ; le preset ne fait que le rendre plus marqué. Aucun gain n'est garanti.
