<p align="center">
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/blob/main/build.gradle.kts"><img src="https://img.shields.io/badge/JetBrains%20IDEs-2025.3%20%7C%202026.2-087CFA?logo=jetbrains&logoColor=white" alt="JetBrains IDEs" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/blob/main/settings.gradle.kts"><img src="https://img.shields.io/badge/Kotlin-2.4.21-7F52FF?logo=kotlin&logoColor=white" alt="Kotlin" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/blob/main/src/dotnet/PerfSentinel.Rider/PerfSentinel.Rider.csproj"><img src="https://img.shields.io/badge/.NET%20Framework-4.7.2-512BD4?logo=dotnet&logoColor=white" alt=".NET" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/ci.yml"><img src="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/security-audit.yml"><img src="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/security-audit.yml/badge.svg" alt="Security Audit" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/codeql.yml"><img src="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/codeql.yml/badge.svg" alt="CodeQL" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/security-audit.yml"><img src="https://img.shields.io/badge/Qodana-JVM%20%7C%20Rider-000000?logo=qodana&logoColor=white" alt="Qodana" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/release.yml"><img src="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/release.yml/badge.svg" alt="Release" /></a>
    <a href="https://github.com/robintra/perf-sentinel-jetbrains-plugin/actions/workflows/release.yml"><img src="https://img.shields.io/badge/JetBrains%20ZIP-signature%20configured-lightgrey?logo=jetbrains&logoColor=white" alt="Signed ZIP" /></a>
</p>

# Perf Sentinel pour les IDE JetBrains

🇬🇧 [English version](README.md)

🌐 **Pour découvrir Perf Sentinel, nous recommandons le site plutôt que ce README :** [perf-sentinel.dev](https://perf-sentinel.dev/fr/), avec une démo en direct, un [guide](https://perf-sentinel.dev/fr/guide), un [synoptique animé](https://perf-sentinel.dev/synoptique/?lang=fr) et la [documentation](https://perf-sentinel.dev/docs/fr/).

Les badges CI, audit quotidien, CodeQL et Qodana renvoient à des exécutions réelles, pas les autres.
Qodana n'a pas de badge d'état propre : le sien est un simple lien vers le
workflow où tournent les deux analyses, la forme que JetBrains recommande.
La signature du ZIP indique `configured` parce qu'elle n'a lieu que lors d'une
release, et le badge de release reste vide jusqu'à la première. Les badges de
version et de téléchargements de la Marketplace sont absents tant que JetBrains
n'a pas attribué le véritable identifiant numérique de la fiche.

## Présentation

Perf Sentinel affiche directement dans les IDE JetBrains les findings de performance d'un daemon `perf-sentinel` en marche. Il fournit une fenêtre d'outils en lecture seule pour les findings, des réglages de daemon propres au projet avec un identifiant optionnel par endpoint, commun à tout l'IDE, une navigation et un surlignage génériques par `filepath:lineno`, et une résolution sémantique optionnelle des symboles pour Java, Kotlin, Python, PHP, Rust, Ruby, JavaScript, TypeScript, Node.js, Go, et C# dans Rider.

Pour les findings SQL qui ne se rattachent à aucun autre langage, la navigation peut partir de la table SQL principale pour trouver une entité unique du projet portant une annotation JPA `@Table` explicite. Si un chemin est rapporté, c'est lui qui décide : il doit finir par `.java`. Sans chemin, un namespace rapporté doit correspondre à une classe Java des sources du projet, et un finding qui ne rapporte ni l'un ni l'autre reste éligible. Une entité qui ne déclare aucun schéma JPA correspond quand même à du SQL qualifié par un schéma, car le schéma vient souvent de la configuration. Deux entités de ce type sont jugées ambiguës et la navigation est refusée. Si l'entité trouvée appartient à une dépendance, le plugin peut naviguer à la place vers l'unique repository Spring Data du projet qui lui est lié.

Le plugin appelle :

```text
GET http://127.0.0.1:4318/api/findings?service=<project>&limit=1000&include_acked=true
```

Ouvrez **Settings | Tools | Perf Sentinel** pour configurer d'autres endpoints de daemon ou remplacer le nom du service. Les findings sont récupérés une fois à l'ouverture du projet, puis à chaque **Refresh**. Il n'y a pas d'interrogation en arrière-plan.

### Identifiants

Un PerfSentinelHub dont le contrôle d'accès est activé, ou un daemon perf-sentinel avec `[daemon] require_read_key = true`, refuse une lecture anonyme. La même page de réglages contient un identifiant optionnel par endpoint : un jeton machine du Hub, ou la `read_api_key` du daemon. Un endpoint tout juste ajouté obtient son champ une fois la liste des endpoints appliquée, et vider un champ efface son identifiant. Apply refuse un identifiant saisi pour un endpoint que la même modification supprime, ainsi qu'un identifiant que le plugin refuserait d'envoyer.

- Un identifiant appartient à l'IDE, pas au projet. Il est gardé dans le coffre de mots de passe de l'IDE, indexé par l'endpoint normalisé, et jamais dans le fichier workspace du projet. Tous les projets qui listent le même endpoint l'utilisent, et vider le champ dans un projet l'efface pour tous.
- Supprimer un endpoint garde son identifiant, car un autre projet peut encore s'en servir. Pour le supprimer aussi, videz son champ dans le même Apply que celui qui retire l'endpoint. **Settings | Appearance & Behavior | System Settings | Passwords** choisit seulement où l'IDE range les secrets, sans pouvoir en lister ni en supprimer un.
- Il est envoyé sous la forme `Authorization: Bearer <secret>`, que le Hub et le daemon lisent tous deux. Le plugin n'a donc pas besoin de savoir auquel des deux correspond un endpoint.
- Il n'est envoyé qu'à un endpoint `https` ou à `localhost`, `127.0.0.1` ou `[::1]`, ce qui couvre une redirection de port. Pour tout autre endpoint en HTTP simple, le plugin n'envoie rien et affiche "A credential is sent only over HTTPS or to this machine."
- Quand un identifiant est défini, une redirection HTTP n'est pas suivie, si bien que le secret n'atteint jamais une autre adresse.
- La journalisation de débogage de `sun.net.www.protocol.http.HttpURLConnection` (**Help | Diagnostic Tools | Debug Log Settings**) fait écrire au JDK chaque en-tête de requête dans `idea.log`. Tant qu'elle est active, le plugin n'envoie pas l'identifiant et dit pourquoi.
- Quand un identifiant est défini, un `401` affiche "Credential missing, expired or revoked for <endpoint>". Un `403` affiche "No grant on this Hub reaches this credential".

### Se connecter avec perf-sentinel login

Un jeton machine est destiné à la CI et aux tableaux de bord. Une personne qui lit un Hub dont le contrôle d'accès est activé se connecte plutôt une fois avec le CLI perf-sentinel, et l'IDE lit ensuite avec ses propres autorisations :

```shell
perf-sentinel login --hub https://hub.example.com
```

- Le plugin lit le fichier de jeton qu'écrit le CLI : `$XDG_CONFIG_HOME/perf-sentinel/hub-token.json` quand `XDG_CONFIG_HOME` est un chemin absolu, sinon `~/.config/perf-sentinel/hub-token.json`, ou `%APPDATA%\perf-sentinel\hub-token.json` sous Windows. Les variables sont lues dans l'environnement que charge l'IDE, celui du shell de connexion sous macOS. Un `XDG_CONFIG_HOME` exporté dans un profil de shell s'applique donc aussi à un IDE lancé depuis le Dock.
- Le fichier contient un seul Hub à la fois : un `perf-sentinel login` vers un autre Hub le remplace. L'endpoint d'un second Hub a besoin de son propre identifiant dans la page de réglages, sinon se connecter à un Hub déconnecte l'IDE de l'autre.
- Le jeton ne va qu'à l'endpoint égal au `hub_url` du fichier, comparé selon la normalisation des endpoints dans les réglages, et seulement quand cet endpoint n'a pas d'identifiant propre. Un identifiant défini dans la page de réglages l'emporte toujours : il a été choisi exprès pour cet endpoint.
- Le fichier est lu avec les mêmes contrôles que ceux du CLI : un lien symbolique ou tout ce qui n'est pas un fichier ordinaire est refusé, sous Unix un fichier que d'autres utilisateurs peuvent lire ou écrire (`mode & 0o077 != 0`) est refusé, et un jeton expiré est refusé avant toute requête. Un jeton refusé ou expiré est signalé sur son endpoint avec la commande qui corrige le problème, et rien n'est envoyé. Un lien ou un fichier illisible ne désigne aucun Hub : il est seulement journalisé, avec son chemin et la raison, et tous les endpoints sont lus sans lui. Le jeton n'apparaît jamais dans un journal, une notification ou un message.
- Le fichier est relu à chaque rafraîchissement : après un nouveau `perf-sentinel login`, le **Refresh** suivant l'utilise, sans redémarrer l'IDE.
- La même règle de transport s'applique : le jeton ne circule qu'en HTTPS ou vers cette machine, et une redirection n'est pas suivie.
- Pour un endpoint sans identifiant propre, un `401` affiche "Not signed in to <endpoint>, or the sign-in expired or was revoked: run `perf-sentinel login --hub <endpoint>`, or set a credential for this endpoint."

Sans fichier de jeton, ou avec un jeton émis par un autre Hub, un endpoint sans identifiant est lu exactement comme avant.

Perf Sentinel ne définit aucun raccourci clavier par défaut. Ouvrez-le depuis la barre des fenêtres d'outils ou **Find Action**, et n'attribuez un raccourci que si vous le souhaitez.

## Développement

- JDK 21
- IntelliJ Platform 2025.3.6.1 avec `since-build` 253
- Kotlin avec la bibliothèque standard et les coroutines fournies par l'IDE
- Qodana JVM Community

La compatibilité est vérifiée sur les versions stables 2025.3 et 2026.2 d'IntelliJ IDEA, Rider, PyCharm, PhpStorm, RustRover, RubyMine, WebStorm et GoLand. Les intégrations de langage sont optionnelles. Le ZIP généré ne contient que du code de Perf Sentinel et se charge même si des plugins de langage sont absents.

Les points d'entrée locaux stables sont :

```text
make verify-fast
make security
make release-check VERSION=0.1.0
```

La partie Rider de `verify-fast` et du contrôle de release demande Windows. La CI
est l'environnement d'exécution multiplateforme de référence.

Pour le test rapide de Rider, servez le finding C# versionné et lancez l'instance de développement de Rider :

```text
python3 tools/rider-fixture-daemon.py
./gradlew runRider
```

Ouvrez `src/test/resources/rider-smoke` dans cette instance. La fixture par défaut cible `Program.cs:18`. Passez `src/test/resources/rider-smoke/semantic-symbols.json` pour vérifier la navigation sémantique en C# vers les méthodes, les constructeurs, les accesseurs de propriétés et les fonctions locales. Les surcharges sans signature d'arguments restent visibles, mais ne sont volontairement pas résolues.

Le ZIP installable est généré dans `build/distributions/` par `buildPlugin`.

## Releases

Les releases stables utilisent des versions `0.MINOR.PATCH`. GitHub construit le plugin
deux fois sous Windows, compare les archives non signées octet par octet, signe le ZIP
vérifié au format natif de JetBrains, puis envoie les mêmes octets signés par l'auteur
à la JetBrains Marketplace et à GitHub. La Marketplace ajoute sa propre signature. Les
releases stables `0.x.y` n'ont pas de suffixe de préversion, mais elles indiquent
toujours une maturité pré-1.0 et peuvent changer la compatibilité d'une version mineure à l'autre.

La vérification publique contrôle le certificat de l'auteur et chaque entrée du plugin.
La Marketplace ajoute une seconde signature JetBrains : les hash des ZIP complets
diffèrent donc, alors que les entrées du plugin restent identiques.
Voir [RELEASING.md](RELEASING.md) (en anglais) pour la liste de contrôle d'activation, les étapes de
release, la vérification publique, la rotation et les procédures de retour en arrière.

## Limites actuelles

- Les findings sont en lecture seule. Les acquittements sont affichés mais ne peuvent pas être modifiés.
- Rider résout les emplacements C# `namespace:function` via ReSharper quand les données directes `filepath:lineno` manquent. Les symboles de métadonnées et les surcharges sans signature d'arguments ne sont volontairement pas résolus.
- La navigation SQL en Java ne déduit pas les noms de table JPA implicites et ne devine pas de cible pour du SQL ambigu, des entités ambiguës, d'autres ORM ou des repositories aux types génériques incomplets.
- Le Split Mode reste désactivé.

## Licence

Perf Sentinel pour les IDE JetBrains est distribué sous la licence GNU Affero General Public License v3.0 uniquement (`AGPL-3.0-only`). Voir [LICENSE](LICENSE).
