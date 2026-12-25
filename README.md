# Українізатор Fallout 3 (100%) (Переклад Google AI Neon)

Повна українська локалізація базової версії **Fallout 3** (Steam / GOG / Retail, без DLC):
- **49,740 / 49,740 рядків** (`100%` тексту гри: меню, Піп-Бой, предмети, навички, перки, термінали, нотатки, квести, локації, NPC, усі діалоги) + **355 системних GMST** (підказки взаємодії, статистика «Загальне» тощо).
- **8 пар 2x HD кириличних шрифтів** (`cp1251`, адаптовані під інтерфейс, Піп-Бой, діалоги, термінали та головне меню).
- **Недеструктивний патч** (`Fallout3_UKR_Menu.esp` — не змінює оригінальний `Fallout3.esm`).

## Готові білди (`output/`)
- `output/Fallout3_UKR_Setup.exe` — єдиний GUI-інсталятор для Windows (автопошук гри, встановлення, бекап та кнопка видалення).
- `output/Fallout3_UKR_Portable.zip` — портативний архів із тим самим інсталятором (`run.cmd`).
- `output/Fallout3_UKR_Menu.esp` — зібраний плагін локалізації.
- `output/fonts/` — усі 16 файлів шрифтів (`UKR_*.fnt` та `UKR_*.tex`).

## Вихідні коди та переклади
- `extract_strings.py` — витягує всі локалізовані рядки з `Fallout3.esm` у `output/fallout3_strings.jsonl`.
- `build_fonts.py` — генерує 8 пар HD-шрифтів (`UKR_*.fnt`/`.tex`) у `output/fonts/` (потрібен Python 3 + Pillow).
- `build_esp.py` — збирає `output/Fallout3_UKR_Menu.esp` із `output/translated_all.jsonl` та `translations_gmst.json`.
- `translations_gmst.json` — переклад системних GMST-рядків (меню, HUD, підказки прицілу, статистика «Загальне»).
- `output/translated_all.jsonl` — повний зведений файл перекладу (49,740 рядків).
- `output/done/`, `output/done2/`, `output/info_split/` — окремі частини перекладу та словники (`*_map.json`).
- `installer/` — вихідники інсталятора (`Install_Fallout3_UKR.ps1`, `run.cmd`, `build_installer.py`).

## Як перезібрати після правок
```powershell
# 1. Перезібрати шрифти (якщо змінював build_fonts.py)
python build_fonts.py

# 2. Перезібрати ESP-патч (якщо правив translated_all.jsonl або translations_gmst.json)
python build_esp.py --translations output/translated_all.jsonl

# 3. Перезібрати інсталятор Fallout3_UKR_Setup.exe та Portable ZIP
python installer\build_installer.py
```
