COMPATIBILITY = {
    # ===== CANON =====
    "CANON 40XL": [
        "Canon PIXMA iP1200",
        "Canon PIXMA iP1600",
        "Canon MP140",
    ],
    "CANON 41XL": [
        "Canon PIXMA iP1200",
        "Canon PIXMA iP1600",
        "Canon MP140",
    ],
    "CANON 445XL": [
        "Canon PIXMA MG2440",
        "Canon PIXMA MG2540",
        "Canon PIXMA MX494",
    ],
    "CANON 446XL": [
        "Canon PIXMA MG2440",
        "Canon PIXMA MG2540",
        "Canon PIXMA MX494",
    ],
    "CANON 719": [
        "Canon LBP6300dn",
        "Canon LBP6650dn",
        "Canon MF5840dn",
    ],
    "CANON 719H": [
        "Canon LBP6300dn",
        "Canon LBP6650dn",
        "Canon MF5880dn",
    ],
    "CANON 051DU (DRUM)": [
        "Canon LBP162dw",
        "Canon MF264dw",
        "Canon MF267dw",
    ],
    "CANON EXV 14 TONER": [
        "Canon iR 2016",
        "Canon iR 2020",
    ],
    "CANON EXV 14 DRUM": [
        "Canon iR 2016",
        "Canon iR 2020",
    ],
    "CANON EXV 18 TONER": [
        "Canon iR 1018",
        "Canon iR 1022",
    ],
    "CANON EXV 42 TONER": [
        "Canon iR 1435",
        "Canon iR 1435i",
    ],
    "CANON EXV 42 DRUM": [
        "Canon iR 1435",
        "Canon iR 1435i",
    ],

    # ===== HP =====
    "HP 12A": [
        "HP LaserJet 1010",
        "HP LaserJet 1015",
        "HP LaserJet 1020",
    ],
    "HP 35A": [
        "HP LaserJet P1005",
        "HP LaserJet P1006",
    ],
    "HP 78A": [
        "HP LaserJet P1566",
        "HP LaserJet P1606dn",
    ],
    "HP 83A": [
        "HP LaserJet M125",
        "HP LaserJet M127",
        "HP LaserJet M225",
    ],
    "HP 83X (737)": [
        "HP LaserJet M201",
        "HP LaserJet M225",
    ],
    "HP 85A": [
        "HP LaserJet P1102",
        "HP LaserJet P1102w",
    ],
    "HP 05X": [
        "HP LaserJet P2035",
        "HP LaserJet P2055",
    ],
    "HP 106A": [
        "HP Laser 107a",
        "HP Laser 107w",
        "HP MFP 135a",
    ],
    "HP 117A (W2070A)BLACK": [
        "HP Color Laser 150",
        "HP Color Laser 178",
    ],
    "HP 226X (052H)": [
        "HP LaserJet M402",
        "HP LaserJet M426",
    ],
    "HP 230X (051H)": [
        "HP LaserJet M404",
        "HP LaserJet M428",
    ],

    # ===== BROTHER =====
    "TN 2075": [
        "Brother HL-2030",
        "Brother HL-2040",
        "Brother DCP-7010",
    ],
    "DR 2075": [
        "Brother HL-2030",
        "Brother HL-2040",
    ],
    "TN 2175": [
        "Brother HL-2140",
        "Brother HL-2150",
    ],
    "TN 2275": [
        "Brother HL-2240",
        "Brother HL-2250",
    ],
    "TN 2375": [
        "Brother HL-L2300",
        "Brother DCP-L2500",
    ],
    "DR 2375": [
        "Brother HL-L2300",
        "Brother DCP-L2500",
    ],

    # ===== SAMSUNG =====
    "SAMSUNG 101S": [
        "Samsung ML-2160",
        "Samsung SCX-3400",
    ],
    "SAMSUNG 104S": [
        "Samsung ML-1660",
        "Samsung ML-1665",
    ],
    "SAMSUNG 111L": [
        "Samsung M2020",
        "Samsung M2070",
    ],
    "SAMSUNG 203E": [
        "Samsung ProXpress M3820",
        "Samsung ProXpress M4020",
    ],
    "SAMSUNG R406 (DRUM)": [
        "Samsung CLP-360",
        "Samsung CLX-3300",
    ],

    # ===== KYOCERA =====
    "TK 1110": [
        "Kyocera FS-1040",
        "Kyocera FS-1020MFP",
    ],
    "DK 1110": [
        "Kyocera FS-1040",
        "Kyocera FS-1020MFP",
    ],
    "TK 1120": [
        "Kyocera FS-1060",
        "Kyocera ECOSYS M2040",
    ],
    "TK 1200": [
        "Kyocera FS-1030",
        "Kyocera FS-1035",
    ],

    # ===== XEROX =====
    "XEROX 106R02778 (3052)": [
        "Xerox Phaser 3052",
        "Xerox WorkCentre 3215",
    ],
    "XEROX 106R04348 (B215)": [
        "Xerox B205",
        "Xerox B215",
    ],
    "XEROX 108R00909 (3140)": [
        "Xerox Phaser 3140",
        "Xerox WorkCentre 3119",
    ],

    # ===== PANTUM =====
    "PANTUM TL 420X": [
        "Pantum P3010",
        "Pantum P3300",
    ],
    "PANTUM DL 420": [
        "Pantum P3010",
        "Pantum P3300",
    ],
    "PANTUM TL 5120X": [
        "Pantum P2500",
        "Pantum M6500",
    ],
    "PANTUM DL 5120": [
        "Pantum P2500",
        "Pantum M6500",
    ],

    # ===== RICOH =====
    "RICOH MP2014 TONER": [
        "Ricoh MP 2014",
        "Ricoh MP 2014D",
    ],
    "RICOH MP2014 DRUM": [
        "Ricoh MP 2014",
        "Ricoh MP 2014D",
    ],
}

from db.session import SessionLocal
from db.models import Cartridge, CartridgePrinter

def seed_cartridge_printers():
    session = SessionLocal()
    added = 0
    skipped = 0

    try:
        for cartridge_model, printers in COMPATIBILITY.items():
            cartridge = session.query(Cartridge).filter_by(
                model=cartridge_model
            ).first()

            if not cartridge:
                skipped += 1
                continue

            for printer in printers:
                exists = session.query(CartridgePrinter).filter_by(
                    cartridge_id=cartridge.id,
                    printer_model=printer
                ).first()

                if exists:
                    continue

                session.add(
                    CartridgePrinter(
                        cartridge_id=cartridge.id,
                        printer_model=printer
                    )
                )
                added += 1

        session.commit()
        print(f"✅ Добавлено связей: {added}")
        print(f"⚠️ Картриджей не найдено: {skipped}")

    finally:
        session.close()


if __name__ == "__main__":
    seed_cartridge_printers()
