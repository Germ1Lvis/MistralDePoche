# Declenchement manuel du build de l exe

Le bouton « Run workflow » de l'onglet Actions n'apparait pas : GitHub ne lit les workflows workflow_dispatch que depuis la branche par defaut (main), ou build-poc.yml n'existe pas.

Ce commit declenche le build via le trigger « push » du workflow.
- 2026-12-28 : build demande par Germain pour test terrain de l'exe.
