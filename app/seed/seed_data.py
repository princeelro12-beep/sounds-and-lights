"""Seed data for the Force Dynamic Pro catalog.

Running the seeder is idempotent: if packages already exist the catalog is
left untouched.  Equipment stock quantities are deliberately finite so the
availability engine has something meaningful to protect.
"""

from __future__ import annotations

from decimal import Decimal

from app.core.config import settings
from app.core.security import hash_password
from app.models.admin import AdminUser
from app.models.enums import (
    AdminRole,
    DiscountType,
    EquipmentCategory,
    PackageCategory,
    PricingModel,
)
from app.models.equipment import Equipment
from app.models.package import Package, PackageItem
from app.models.promo import PromoCode
from sqlalchemy import select
from sqlalchemy.orm import Session

# --------------------------------------------------------------------------- #
# Equipment
# --------------------------------------------------------------------------- #
# (name, slug, category, brand, model, stock, unit_value, description, specs)
EQUIPMENT: list[dict] = [
    # ------------------------------------------------------------------ PA
    {
        "name": "QSC K12.2 Powered Speaker",
        "slug": "qsc-k12-2-powered-speaker",
        "category": EquipmentCategory.SPEAKER,
        "brand": "QSC",
        "model_name": "K12.2",
        "stock_quantity": 8,
        "unit_price": Decimal("450.00"),
        "description": '12" powered two-way loudspeaker with 2,000 W of Class-D amplification.',
        "specs": {
            "power": "2000 W (bi-amp)",
            "coverage": "75°",
            "weight": "27.9 kg",
            "input": 'XLR / 1/4"',
        },
    },
    {
        "name": "JBL PRX412M Powered Speaker",
        "slug": "jbl-prx412m-powered-speaker",
        "category": EquipmentCategory.SPEAKER,
        "brand": "JBL",
        "model_name": "PRX412M",
        "stock_quantity": 6,
        "unit_price": Decimal("380.00"),
        "description": '12" powered loudspeaker built for touring-grade punch and reliability.',
        "specs": {
            "power": "1500 W",
            "coverage": "90°",
            "weight": "19.8 kg",
            "input": "XLR",
        },
    },
    {
        "name": "Mackie SRM450 Powered Speaker",
        "slug": "mackie-srm450-powered-speaker",
        "category": EquipmentCategory.SPEAKER,
        "brand": "Mackie",
        "model_name": "SRM450",
        "stock_quantity": 6,
        "unit_price": Decimal("320.00"),
        "description": 'Affordable 12" powered speaker for speeches and small receptions.',
        "specs": {
            "power": "1200 W",
            "coverage": "80°",
            "weight": "16.3 kg",
            "input": 'XLR / 1/4"',
        },
    },
    {
        "name": "d&b audiotechnik M4 Line Array",
        "slug": "db-m4-line-array",
        "category": EquipmentCategory.SPEAKER,
        "brand": "d&b audiotechnik",
        "model_name": "M4",
        "stock_quantity": 4,
        "unit_price": Decimal("2400.00"),
        "description": "Compact line array box for main-stage reinforcement with even SPL coverage.",
        "specs": {
            "power": "1400 W",
            "coverage": "80°",
            "weight": "41 kg",
            "max_spl": "132 dB",
        },
    },
    {
        "name": "d&b audiotechnik M2 Line Array",
        "slug": "db-m2-line-array",
        "category": EquipmentCategory.SPEAKER,
        "brand": "d&b audiotechnik",
        "model_name": "M2",
        "stock_quantity": 4,
        "unit_price": Decimal("1900.00"),
        "description": " flown or ground-stacked line array cabinet for stage and festival use.",
        "specs": {"power": "1250 W", "coverage": "100°", "weight": "36 kg"},
    },
    # --------------------------------------------------------------- subs
    {
        "name": "JBL PRX418S Subwoofer",
        "slug": "jbl-prx418s-subwoofer",
        "category": EquipmentCategory.SUBWOOFER,
        "brand": "JBL",
        "model_name": "PRX418S",
        "stock_quantity": 4,
        "unit_price": Decimal("520.00"),
        "description": '18" powered subwoofer delivering serious low-end for dance floors.',
        "specs": {
            "power": "1600 W",
            "size": '18"',
            "frequency": "32 Hz - 120 Hz",
            "weight": "37 kg",
        },
    },
    {
        "name": "d&b audiotechnik S8 Subwoofer",
        "slug": "db-s8-subwoofer",
        "category": EquipmentCategory.SUBWOOFER,
        "brand": "d&b audiotechnik",
        "model_name": "S8",
        "stock_quantity": 4,
        "unit_price": Decimal("2600.00"),
        "description": "Cardioid-capable touring subwoofer for high-SPL festival main stages.",
        "specs": {
            "power": "2600 W",
            "size": '18"',
            "frequency": "28 Hz - 120 Hz",
            "weight": "58 kg",
        },
    },
    {
        "name": "QSC KS118 Subwoofer",
        "slug": "qsc-ks118-subwoofer",
        "category": EquipmentCategory.SUBWOOFER,
        "brand": "QSC",
        "model_name": "KS118",
        "stock_quantity": 2,
        "unit_price": Decimal("640.00"),
        "description": '18" cardioid subwoofer for ceremonies and broadcast-style reinforcement.',
        "specs": {
            "power": "2000 W",
            "size": '18"',
            "frequency": "35 Hz - 130 Hz",
            "weight": "39 kg",
        },
    },
    # ------------------------------------------------------------- mixing
    {
        "name": "Yamaha MG16XU Mixer",
        "slug": "yamaha-mg16xu-mixer",
        "category": EquipmentCategory.MIXER,
        "brand": "Yamaha",
        "model_name": "MG16XU",
        "stock_quantity": 6,
        "unit_price": Decimal("290.00"),
        "description": "16-channel analog mixer with USB audio interface for DJ and band use.",
        "specs": {
            "channels": 16,
            "buses": 6,
            "effects": "SPX digital",
            "usb": "2-track / 16-track",
        },
    },
    {
        "name": "Behringer X Air 18-Channel Mixer",
        "slug": "behringer-xair-18-mixer",
        "category": EquipmentCategory.MIXER,
        "brand": "Behringer",
        "model_name": "X Air 18",
        "stock_quantity": 4,
        "unit_price": Decimal("380.00"),
        "description": "18-channel digital mixer with Wi-Fi control from tablet or phone.",
        "specs": {"channels": 18, "buses": 8, "wifi": "Yes", "app": "MixerGo"},
    },
    {
        "name": "QSC Q-SYS Core 8 Audio Processor",
        "slug": "qsc-qsys-core-8",
        "category": EquipmentCategory.MIXER,
        "brand": "QSC",
        "model_name": "Q-SYS Core 8",
        "stock_quantity": 2,
        "unit_price": Decimal("1900.00"),
        "description": "Networked DSP and control system for large multi-zone concert deployments.",
        "specs": {
            "inputs": 8,
            "outputs": 8,
            "control": "Q-SYS Designer",
            "dsp": "96 kHz",
        },
    },
    {
        "name": "Behringer iNuke NU6000DSP Amplifier",
        "slug": "behringer-inuke-nu6000dsp",
        "category": EquipmentCategory.AMPLIFIER,
        "brand": "Behringer",
        "model_name": "NU6000DSP",
        "stock_quantity": 4,
        "unit_price": Decimal("640.00"),
        "description": "4-channel Class-D amplifier with onboard DSP for passive speaker stacks.",
        "specs": {
            "channels": 4,
            "power": "6000 W total",
            "dsp": "24-bit",
            "bridging": "Yes",
        },
    },
    # ---------------------------------------------------------- microphones
    {
        "name": "Shure SM58 Vocal Microphone",
        "slug": "shure-sm58-microphone",
        "category": EquipmentCategory.MICROPHONE,
        "brand": "Shure",
        "model_name": "SM58",
        "stock_quantity": 12,
        "unit_price": Decimal("95.00"),
        "description": "The industry-standard dynamic handheld for vocals and speeches.",
        "specs": {
            "type": "Dynamic cardioid",
            "frequency": "50 Hz - 15 kHz",
            "connector": "XLR",
        },
    },
    {
        "name": "Shure Beta 58A Microphone",
        "slug": "shure-beta-58a-microphone",
        "category": EquipmentCategory.MICROPHONE,
        "brand": "Shure",
        "model_name": "Beta 58A",
        "stock_quantity": 8,
        "unit_price": Decimal("140.00"),
        "description": "Supercardioid handheld with a tight pattern for noisy stages.",
        "specs": {"type": "Dynamic supercardioid", "frequency": "50 Hz - 16 kHz"},
    },
    {
        "name": "Sennheiser e845 Handheld Microphone",
        "slug": "sennheiser-e845-microphone",
        "category": EquipmentCategory.MICROPHONE,
        "brand": "Sennheiser",
        "model_name": "e845",
        "stock_quantity": 10,
        "unit_price": Decimal("210.00"),
        "description": "Broadcast-grade supercardioid microphone for MCs and presenters.",
        "specs": {
            "type": "Dynamic supercardioid",
            "frequency": "50 Hz - 15 kHz",
            "pattern": "Tight",
        },
    },
    {
        "name": "Shure Axient Digital Wireless (2-Handheld)",
        "slug": "shure-axient-wireless-handheld",
        "category": EquipmentCategory.MICROPHONE,
        "brand": "Shure",
        "model_name": "Axient AD4Q",
        "stock_quantity": 4,
        "unit_price": Decimal("780.00"),
        "description": "Two-channel digital wireless system with handheld transmitters and receivers.",
        "specs": {
            "channels": 2,
            "range": "100 m line-of-sight",
            "frequency": "470 - 952 MHz",
        },
    },
    {
        "name": "Sennheiser ME2 Lavalier + Bodypack",
        "slug": "sennheiser-me2-lavalier",
        "category": EquipmentCategory.MICROPHONE,
        "brand": "Sennheiser",
        "model_name": "ME2",
        "stock_quantity": 6,
        "unit_price": Decimal("330.00"),
        "description": "Discrete lavalier transmitter for ceremony toasts and officiants.",
        "specs": {
            "type": "Condenser omni",
            "battery": "Up to 9 hours",
            "connector": "3.5 mm locking",
        },
    },
    {
        "name": "Shure SM7B Studio Microphone",
        "slug": "shure-sm7b-microphone",
        "category": EquipmentCategory.MICROPHONE,
        "brand": "Shure",
        "model_name": "SM7B",
        "stock_quantity": 3,
        "unit_price": Decimal("340.00"),
        "description": "Dynamic broadcast microphone for podcast, keynote and studio announcements.",
        "specs": {
            "type": "Dynamic cardioid",
            "frequency": "50 Hz - 20 kHz",
            "features": "Internal shock mount",
        },
    },
    # ------------------------------------------------------------ monitors
    {
        "name": 'Yamaha SM5 10" Stage Monitor',
        "slug": "yamaha-sm5-monitor",
        "category": EquipmentCategory.MONITOR,
        "brand": "Yamaha",
        "model_name": "SM5",
        "stock_quantity": 8,
        "unit_price": Decimal("180.00"),
        "description": '10" wedge monitor giving vocalists a dedicated foldback mix.',
        "specs": {"power": "450 W", "size": '10"', "input": "XLR"},
    },
    {
        "name": "QSC CP12 Powered Monitor",
        "slug": "qsc-cp12-monitor",
        "category": EquipmentCategory.MONITOR,
        "brand": "QSC",
        "model_name": "CP12",
        "stock_quantity": 6,
        "unit_price": Decimal("230.00"),
        "description": '12" powered wedge with DSP presets for fast, reliable foldback.',
        "specs": {"power": "1400 W", "size": '12"', "dsp": "Yes"},
    },
    # ------------------------------------------------------------ lighting
    {
        "name": "Chauvet DJ Spot 230 Moving Head",
        "slug": "chauvet-spot-230-moving-head",
        "category": EquipmentCategory.MOVING_HEAD,
        "brand": "Chauvet DJ",
        "model_name": "Spot 230",
        "stock_quantity": 8,
        "unit_price": Decimal("420.00"),
        "description": "230 W LED moving head with crisp focus, gobo and colour wheels.",
        "specs": {"led": "230 W", "pan": "540°", "zoom": "Yes", "gobos": "7"},
    },
    {
        "name": "Robe MegaPointe Spot",
        "slug": "robe-megapointe-spot",
        "category": EquipmentCategory.MOVING_HEAD,
        "brand": "Robe",
        "model_name": "MegaPointe",
        "stock_quantity": 4,
        "unit_price": Decimal("1150.00"),
        "description": "High-output moving head used for large-stage beams and audience sweeps.",
        "specs": {"led": "120 W", "pan": "540°", "zoom": "Yes", "strobe": "Yes"},
    },
    {
        "name": "Chauvet DJ SlimPar Pro USB Par",
        "slug": "chauvet-slimpar-pro-usb",
        "category": EquipmentCategory.LIGHTING,
        "brand": "Chauvet DJ",
        "model_name": "SlimPar Pro USB",
        "stock_quantity": 24,
        "unit_price": Decimal("95.00"),
        "description": "Battery-free RGBWAU par can for uplighting and wash effects.",
        "specs": {
            "led": "100 W (12 x 8 W)",
            "colours": "RGBWAU",
            "control": "DMX / USB",
        },
    },
    {
        "name": "LED Wash 18x3W RGBW Fixture",
        "slug": "led-wash-18x3w-rgbw",
        "category": EquipmentCategory.LIGHTING,
        "brand": "Force Dynamic",
        "model_name": "Wash RGBW 18",
        "stock_quantity": 16,
        "unit_price": Decimal("110.00"),
        "description": "Compact RGBW wash fixture for stage and room colour.",
        "specs": {"led": "54 W (18 x 3 W)", "colours": "RGBW", "control": "DMX"},
    },
    {
        "name": "Chauvet DJ Ovation E-260WW Ellipsoidal",
        "slug": "chauvet-ovation-e260ww",
        "category": EquipmentCategory.LIGHTING,
        "brand": "Chauvet DJ",
        "model_name": "Ovation E-260WW",
        "stock_quantity": 8,
        "unit_price": Decimal("310.00"),
        "description": "Soft-edged white LED profile for elegant table and stage washes.",
        "specs": {"led": "260 W", "beam": "50°", "focus": "Manual", "control": "DMX"},
    },
    {
        "name": "Look Viper 1200W Follow Spot",
        "slug": "look-viper-1200w-follow-spot",
        "category": EquipmentCategory.LIGHTING,
        "brand": "Look",
        "model_name": "Viper 1200",
        "stock_quantity": 2,
        "unit_price": Decimal("1650.00"),
        "description": "Operator-controlled follow spot for ceremonies and headline moments.",
        "specs": {
            "led": "1200 W",
            "iris": "5 - 30°",
            "strobe": "Yes",
            "control": "Manual + DMX",
        },
    },
    {
        "name": "Amerex LED Strobe / Blinder",
        "slug": "amerex-led-strobe",
        "category": EquipmentCategory.EFFECT,
        "brand": "Amerex",
        "model_name": "LED Strobe",
        "stock_quantity": 6,
        "unit_price": Decimal("130.00"),
        "description": "High-output LED strobe for dance-floor energy and dramatic reveals.",
        "specs": {"led": "100 W", "flash": "1 - 20 fps", "control": "DMX / sound"},
    },
    {
        "name": "Chauvet DJ Blinder 2 Audience Light",
        "slug": "chauvet-blinder-2",
        "category": EquipmentCategory.EFFECT,
        "brand": "Chauvet DJ",
        "model_name": "Blinder 2",
        "stock_quantity": 6,
        "unit_price": Decimal("210.00"),
        "description": "Two-cell audience blinder for warm crowd-facing light.",
        "specs": {"power": "150 W", "control": "DMX"},
    },
    {
        "name": "Look Viper Haze Machine",
        "slug": "look-viper-haze-machine",
        "category": EquipmentCategory.EFFECT,
        "brand": "Look",
        "model_name": "Viper Haze",
        "stock_quantity": 4,
        "unit_price": Decimal("160.00"),
        "description": "Low-noise haze machine for visible light beams and atmospheric depth.",
        "specs": {"output": "High", "noise": "Low", "control": "DMX"},
    },
    # --------------------------------------------------------------- stage
    {
        "name": "Stage Deck 4x8ft Sectional",
        "slug": "stage-deck-4x8-sectional",
        "category": EquipmentCategory.STAGE,
        "brand": "Force Dynamic",
        "model_name": "Deck 4x8",
        "stock_quantity": 16,
        "unit_price": Decimal("120.00"),
        "description": "Locking 4x8 ft black stage deck with adjustable height legs.",
        "specs": {
            "size": "4 x 8 ft",
            "height": 'Adjustable 8" - 48"',
            "load": "750 lbs / sq ft",
        },
    },
    {
        "name": "Box Truss 10ft Section",
        "slug": "box-truss-10ft-section",
        "category": EquipmentCategory.STAGE,
        "brand": "Force Dynamic",
        "model_name": "Truss 10ft",
        "stock_quantity": 24,
        "unit_price": Decimal("85.00"),
        "description": '12" box truss for rigging lights, screens and banners.',
        "specs": {"length": "10 ft", "size": '12" box', "material": "Aluminium"},
    },
    {
        "name": "Truss Clamp & Safety Bond Set",
        "slug": "truss-clamp-safety-bond-set",
        "category": EquipmentCategory.STAGE,
        "brand": "Force Dynamic",
        "model_name": "Safety Set",
        "stock_quantity": 40,
        "unit_price": Decimal("18.00"),
        "description": "Rated truss clamps with secondary safety bonds for compliant rigging.",
        "specs": {"load": "1000 lbs WLL", "quantity": "Per set of 4"},
    },
    # ------------------------------------------------------------------ AV
    {
        "name": "Eiki 12,000 Lumen Projector",
        "slug": "eiki-12000-lumen-projector",
        "category": EquipmentCategory.AV,
        "brand": "Eiki",
        "model_name": "PRO-JectorX",
        "stock_quantity": 2,
        "unit_price": Decimal("2100.00"),
        "description": "Bright DLP projector for presentations and large-format video.",
        "specs": {
            "brightness": "12,000 lm",
            "resolution": "1920 x 1200",
            "input": "HDMI / VGA",
        },
    },
    {
        "name": '90" Portable Projection Screen',
        "slug": "90-inch-projection-screen",
        "category": EquipmentCategory.AV,
        "brand": "Force Dynamic",
        "model_name": "Screen 90",
        "stock_quantity": 4,
        "unit_price": Decimal("140.00"),
        "description": "Fast-deploy tripod projection screen with a matte surface.",
        "specs": {"size": '90" diagonal', "aspect": "16:9", "surface": "Matte white"},
    },
    {
        "name": "Chauvet DJ DJ-WIN 2.2m LED Wall Panel",
        "slug": "chauvet-djwin-led-panel",
        "category": EquipmentCategory.LED_PANEL,
        "brand": "Chauvet DJ",
        "model_name": "DJ-WIN",
        "stock_quantity": 40,
        "unit_price": Decimal("290.00"),
        "description": "Modular 2.2 mm LED panel for video walls and branding.",
        "specs": {
            "pixel_pitch": "2.2 mm",
            "size": "500 x 500 mm",
            "brightness": "1500 nits",
        },
    },
    # --------------------------------------------------------------- power
    {
        "name": "Generac MMG45 Portable Generator 5kW",
        "slug": "generac-mmg45-generator",
        "category": EquipmentCategory.POWER,
        "brand": "Generac",
        "model_name": "MMG45",
        "stock_quantity": 4,
        "unit_price": Decimal("420.00"),
        "description": "Quiet 5 kW generator for venues without sufficient power.",
        "specs": {
            "output": "5000 W",
            "fuel": "Propane / gasoline",
            "runtime": "Up to 10 hours",
        },
    },
    {
        "name": "Power Distribution Box 32A",
        "slug": "power-distribution-box-32a",
        "category": EquipmentCategory.POWER,
        "brand": "Force Dynamic",
        "model_name": "PDB 32A",
        "stock_quantity": 6,
        "unit_price": Decimal("130.00"),
        "description": "Weather-rated distro box with RCD protection for safe cable runs.",
        "specs": {"rating": "32 A", "protection": "RCD", "sockets": "8 x 16 A"},
    },
]

# --------------------------------------------------------------------------- #
# Add-ons
# --------------------------------------------------------------------------- #
# (name, slug, price, stock, description, technician_hours, technician_rate)
ADD_ONS: list[dict] = [
    {
        "name": "Extra Wireless Handheld Microphone",
        "slug": "addon-extra-wireless-microphone",
        "addon_price": Decimal("75.00"),
        "stock_quantity": 10,
        "description": "Additional wireless handheld with bodypack receiver.",
    },
    {
        "name": "Extra Monitor Wedge + Cover",
        "slug": "addon-extra-monitor-wedge",
        "addon_price": Decimal("60.00"),
        "stock_quantity": 8,
        "description": 'Additional 10" floor monitor with weather cover.',
    },
    {
        "name": "Additional Subwoofer",
        "slug": "addon-additional-subwoofer",
        "addon_price": Decimal("180.00"),
        "stock_quantity": 4,
        "description": 'Extra 18" powered subwoofer for extra low-end weight.',
    },
    {
        "name": "LED Dance Floor 12x12",
        "slug": "addon-led-dance-floor",
        "addon_price": Decimal("450.00"),
        "stock_quantity": 3,
        "description": "12x12 ft illuminated dance floor with modular panels.",
    },
    {
        "name": "Premium Stage Upgrade",
        "slug": "addon-premium-stage-upgrade",
        "addon_price": Decimal("350.00"),
        "stock_quantity": 8,
        "description": "Black premium deck with chrome trim and skirt for the full stage face.",
    },
    {
        "name": "Additional Technician",
        "slug": "addon-additional-technician",
        "addon_price": Decimal("220.00"),
        "stock_quantity": 10,
        "description": "Extra on-site sound engineer for the full event duration.",
        "technician_hours": Decimal("5.00"),
        "technician_rate": Decimal("44.00"),
    },
    {
        "name": "Generator 5kW (10 Hour)",
        "slug": "addon-generator-10h",
        "addon_price": Decimal("180.00"),
        "stock_quantity": 4,
        "description": "Quiet generator sized for a full event, including fuel.",
    },
    {
        "name": "Haze Machine",
        "slug": "addon-haze-machine",
        "addon_price": Decimal("120.00"),
        "stock_quantity": 4,
        "description": "Atmospheric haze for visible beams and depth.",
    },
    {
        "name": "Additional Moving Head",
        "slug": "addon-additional-moving-head",
        "addon_price": Decimal("150.00"),
        "stock_quantity": 8,
        "description": "Extra 230 W moving head with clamp and safety bond.",
    },
    {
        "name": "Uplighting Set (12 Fixtures)",
        "slug": "addon-uplighting-set",
        "addon_price": Decimal("220.00"),
        "stock_quantity": 6,
        "description": "Twelve RGBWAU uplighters with cabling for room ambience.",
    },
    {
        "name": "Projection Package (Projector + Screen)",
        "slug": "addon-projection-package",
        "addon_price": Decimal("320.00"),
        "stock_quantity": 2,
        "description": '12,000 lumen projector with 90" screen, cables and operator.',
        "technician_hours": Decimal("3.00"),
        "technician_rate": Decimal("44.00"),
    },
    {
        "name": "Extended Load-in Crew (per hour)",
        "slug": "addon-extended-loadin-crew",
        "addon_price": Decimal("90.00"),
        "stock_quantity": 20,
        "description": "Additional crew hour for early load-in or late strike.",
    },
    {
        "name": "Overnight Equipment Security",
        "slug": "addon-overnight-security",
        "addon_price": Decimal("150.00"),
        "stock_quantity": 10,
        "description": "Guarded overnight storage of equipment on site.",
    },
    {
        "name": "Travel & Transport (per km)",
        "slug": "addon-travel-transport",
        "addon_price": Decimal("1.50"),
        "stock_quantity": 1000,
        "description": "Charged per kilometre of round-trip transport.",
    },
]


# --------------------------------------------------------------------------- #
# Packages
# --------------------------------------------------------------------------- #
PACKAGES: list[dict] = [
    {
        "name": "Acoustic Set",
        "slug": "acoustic-set",
        "category": PackageCategory.ACOUSTIC,
        "tagline": "Intimate gatherings, unplugged and crystal clear",
        "description": (
            "A compact, self-contained PA for intimate events — acoustic duos, "
            "open mics, small indoor celebrations and rehearsal spaces. Two "
            "powered tops, a compact mixer and vocal mics give you a clean, "
            "balanced sound without a full crew."
        ),
        "pricing_model": PricingModel.FLAT,
        "base_price": Decimal("350.00"),
        "per_guest_price": Decimal("0.00"),
        "min_guests": 0,
        "max_guests": 80,
        "setup_minutes": 45,
        "teardown_minutes": 45,
        "delivery_base_fee": Decimal("75.00"),
        "delivery_per_km": Decimal("1.50"),
        "is_featured": True,
        "sort_order": 1,
        "items": [
            ("qsc-k12-2-powered-speaker", 2),
            ("yamaha-mg16xu-mixer", 1),
            ("shure-sm58-microphone", 2),
            ("yamaha-sm5-monitor", 1),
            ("shure-sm7b-microphone", 1),
        ],
    },
    {
        "name": "DJ Party Package",
        "slug": "dj-party-package",
        "category": PackageCategory.DJ,
        "tagline": "Punchy, dance-ready PA with club-grade lighting",
        "description": (
            "Everything a DJ needs to fill a room: four powered tops, twin "
            "subwoofers, a wireless mic for the MC and a programmable light "
            "wash that follows the beat. Scales with your guest count."
        ),
        "pricing_model": PricingModel.PER_GUEST,
        "base_price": Decimal("400.00"),
        "per_guest_price": Decimal("4.50"),
        "min_guests": 80,
        "max_guests": 300,
        "setup_minutes": 60,
        "teardown_minutes": 60,
        "delivery_base_fee": Decimal("95.00"),
        "delivery_per_km": Decimal("1.50"),
        "is_featured": True,
        "sort_order": 2,
        "items": [
            ("jbl-prx412m-powered-speaker", 4),
            ("jbl-prx418s-subwoofer", 2),
            ("yamaha-mg16xu-mixer", 1),
            ("shure-sm58-microphone", 2),
            ("shure-axient-wireless-handheld", 1),
            ("yamaha-sm5-monitor", 2),
            ("chauvet-slimpar-pro-usb", 6),
            ("led-wash-18x3w-rgbw", 4),
            ("amerex-led-strobe", 1),
        ],
    },
    {
        "name": "Wedding Package",
        "slug": "wedding-package",
        "category": PackageCategory.WEDDING,
        "tagline": "Ceremony clarity plus a reception that dances all night",
        "description": (
            "Our most requested package. Broadcast-quality speech reinforcement "
            "for the ceremony, a full dance-floor PA, wireless mics for the "
            "vows, elegant warm lighting and a riser for the band. Delivered, "
            "installed, operated and struck."
        ),
        "pricing_model": PricingModel.PER_GUEST,
        "base_price": Decimal("750.00"),
        "per_guest_price": Decimal("6.00"),
        "min_guests": 100,
        "max_guests": 400,
        "setup_minutes": 90,
        "teardown_minutes": 90,
        "delivery_base_fee": Decimal("125.00"),
        "delivery_per_km": Decimal("1.50"),
        "is_featured": True,
        "sort_order": 3,
        "items": [
            ("qsc-k12-2-powered-speaker", 4),
            ("jbl-prx418s-subwoofer", 2),
            ("behringer-xair-18-mixer", 1),
            ("shure-sm58-microphone", 4),
            ("shure-axient-wireless-handheld", 2),
            ("sennheiser-me2-lavalier", 2),
            ("yamaha-sm5-monitor", 4),
            ("chauvet-slimpar-pro-usb", 10),
            ("chauvet-ovation-e260ww", 4),
            ("led-wash-18x3w-rgbw", 6),
            ("stage-deck-4x8-sectional", 2),
            ("generac-mmg45-generator", 1),
            ("power-distribution-box-32a", 1),
        ],
    },
    {
        "name": "Corporate Conference AV",
        "slug": "corporate-conference-av",
        "category": PackageCategory.CORPORATE,
        "tagline": "Presentation-grade audio, video and lighting",
        "description": (
            "For conferences, product launches and town halls. A clean PA for "
            "panels, a lectern mic, a bright projector with screen, front-fill "
            "lighting and backup power. Includes a technician for the full call time."
        ),
        "pricing_model": PricingModel.FLAT,
        "base_price": Decimal("1250.00"),
        "per_guest_price": Decimal("1.25"),
        "min_guests": 50,
        "max_guests": 500,
        "setup_minutes": 60,
        "teardown_minutes": 45,
        "delivery_base_fee": Decimal("110.00"),
        "delivery_per_km": Decimal("1.50"),
        "is_featured": False,
        "sort_order": 4,
        "items": [
            ("qsc-k12-2-powered-speaker", 4),
            ("yamaha-mg16xu-mixer", 1),
            ("shure-sm58-microphone", 2),
            ("sennheiser-me2-lavalier", 1),
            ("eiki-12000-lumen-projector", 1),
            ("90-inch-projection-screen", 1),
            ("chauvet-ovation-e260ww", 2),
            ("generac-mmg45-generator", 1),
        ],
    },
    {
        "name": "Festival / Outdoor Stage",
        "slug": "festival-outdoor-stage",
        "category": PackageCategory.FESTIVAL,
        "tagline": "Weather-ready stage PA and lighting for open-air crowds",
        "description": (
            "A touring-style outdoor deployment: a full front-of-house PA, "
            "sub stacks, moving heads, a raised stage with truss rigging and "
            "on-site generation. Weather-rated and crewed for the full event."
        ),
        "pricing_model": PricingModel.PER_GUEST,
        "base_price": Decimal("2800.00"),
        "per_guest_price": Decimal("2.90"),
        "min_guests": 500,
        "max_guests": 5000,
        "setup_minutes": 180,
        "teardown_minutes": 150,
        "delivery_base_fee": Decimal("350.00"),
        "delivery_per_km": Decimal("2.25"),
        "is_featured": False,
        "sort_order": 5,
        "items": [
            ("jbl-prx412m-powered-speaker", 6),
            ("jbl-prx418s-subwoofer", 4),
            ("behringer-xair-18-mixer", 1),
            ("shure-sm58-microphone", 4),
            ("shure-axient-wireless-handheld", 3),
            ("yamaha-sm5-monitor", 4),
            ("chauvet-slimpar-pro-usb", 12),
            ("led-wash-18x3w-rgbw", 8),
            ("chauvet-spot-230-moving-head", 6),
            ("amerex-led-strobe", 2),
            ("stage-deck-4x8-sectional", 10),
            ("box-truss-10ft-section", 12),
            ("generac-mmg45-generator", 2),
            ("power-distribution-box-32a", 2),
        ],
    },
    {
        "name": "Major Concert Setup",
        "slug": "major-concert-setup",
        "category": PackageCategory.CONCERT,
        "tagline": "Line-array touring rig with full production support",
        "description": (
            "Our flagship deployment. Flown line array with cardioid sub "
            "stacks, networked DSP, an LED video wall, moving-head lighting, "
            "a trussed stage and full crew: audio engineers, lighting "
            "operator, stage crew and a dedicated production manager."
        ),
        "pricing_model": PricingModel.PER_GUEST,
        "base_price": Decimal("3500.00"),
        "per_guest_price": Decimal("3.25"),
        "min_guests": 800,
        "max_guests": 5000,
        "setup_minutes": 240,
        "teardown_minutes": 240,
        "delivery_base_fee": Decimal("650.00"),
        "delivery_per_km": Decimal("2.75"),
        "is_featured": True,
        "sort_order": 6,
        "items": [
            ("db-m4-line-array", 4),
            ("db-s8-subwoofer", 4),
            ("qsc-qsys-core-8", 2),
            ("behringer-inuke-nu6000dsp", 2),
            ("shure-sm58-microphone", 6),
            ("shure-axient-wireless-handheld", 4),
            ("sennheiser-e845-microphone", 4),
            ("chauvet-spot-230-moving-head", 8),
            ("robe-megapointe-spot", 4),
            ("led-wash-18x3w-rgbw", 12),
            ("chauvet-djwin-led-panel", 24),
            ("look-viper-1200w-follow-spot", 2),
            ("stage-deck-4x8-sectional", 12),
            ("box-truss-10ft-section", 20),
            ("truss-clamp-safety-bond-set", 16),
            ("generac-mmg45-generator", 4),
            ("power-distribution-box-32a", 3),
        ],
    },
]


# --------------------------------------------------------------------------- #
# Promo codes
# --------------------------------------------------------------------------- #
PROMO_CODES: list[dict] = [
    {
        "code": "WELCOME10",
        "description": "10% off your first booking",
        "discount_type": DiscountType.PERCENT,
        "value": Decimal("10.00"),
        "min_subtotal": Decimal("500.00"),
        "max_uses": 500,
    },
    {
        "code": "WED150",
        "description": "$150 off wedding and event packages",
        "discount_type": DiscountType.FIXED,
        "value": Decimal("150.00"),
        "min_subtotal": Decimal("1000.00"),
        "max_uses": 200,
    },
    {
        "code": "FESTIVAL20",
        "description": "20% off festival and concert packages",
        "discount_type": DiscountType.PERCENT,
        "value": Decimal("20.00"),
        "min_subtotal": Decimal("2500.00"),
        "max_uses": 100,
    },
]


def seed_database(session: Session) -> dict[str, int]:
    """Populate the catalog. Returns a summary of what was created."""
    existing = session.scalar(select(Package).limit(1))
    if existing is not None:
        return {"skipped": 1}

    equipment_by_slug: dict[str, Equipment] = {}

    for row in EQUIPMENT:
        item = Equipment(
            name=row["name"],
            slug=row["slug"],
            category=row["category"],
            brand=row.get("brand"),
            model_name=row.get("model_name"),
            description=row.get("description"),
            specs=row.get("specs", {}),
            stock_quantity=row["stock_quantity"],
            unit_price=row["unit_price"],
            is_addon=False,
            addon_price=Decimal("0.00"),
            image_url=None,
            is_active=True,
        )
        session.add(item)
        equipment_by_slug[item.slug] = item

    for row in ADD_ONS:
        item = Equipment(
            name=row["name"],
            slug=row["slug"],
            category=EquipmentCategory.ACCESSORY,
            brand="Force Dynamic",
            model_name=None,
            description=row.get("description"),
            specs={},
            stock_quantity=row["stock_quantity"],
            unit_price=Decimal("0.00"),
            is_addon=True,
            addon_price=row["addon_price"],
            technician_hours=row.get("technician_hours", Decimal("0.00")),
            technician_rate=row.get("technician_rate", Decimal("0.00")),
            image_url=None,
            is_active=True,
        )
        session.add(item)
        equipment_by_slug[item.slug] = item

    session.flush()

    for row in PACKAGES:
        package = Package(
            name=row["name"],
            slug=row["slug"],
            tagline=row["tagline"],
            description=row["description"],
            category=row["category"],
            pricing_model=row["pricing_model"],
            base_price=row["base_price"],
            per_guest_price=row["per_guest_price"],
            min_guests=row["min_guests"],
            max_guests=row["max_guests"],
            setup_minutes=row["setup_minutes"],
            teardown_minutes=row["teardown_minutes"],
            delivery_base_fee=row["delivery_base_fee"],
            delivery_per_km=row["delivery_per_km"],
            deposit_rate=None,
            is_featured=row["is_featured"],
            is_active=True,
            sort_order=row["sort_order"],
            image_url=None,
        )
        session.add(package)
        session.flush()
        for equipment_slug, quantity in row["items"]:
            session.add(
                PackageItem(
                    package_id=package.id,
                    equipment_id=equipment_by_slug[equipment_slug].id,
                    quantity=quantity,
                )
            )

    for row in PROMO_CODES:
        session.add(
            PromoCode(
                code=row["code"],
                description=row["description"],
                discount_type=row["discount_type"],
                value=row["value"],
                min_subtotal=row["min_subtotal"],
                max_uses=row["max_uses"],
                uses_count=0,
                is_active=True,
            )
        )

    admin = session.scalar(select(AdminUser).where(AdminUser.username == settings.admin_username))
    if admin is None:
        session.add(
            AdminUser(
                username=settings.admin_username,
                email=settings.admin_email,
                password_hash=hash_password(settings.admin_password),
                full_name="Operations Manager",
                role=AdminRole.ADMIN,
                is_active=True,
            )
        )

    session.commit()
    return {
        "equipment": len(EQUIPMENT) + len(ADD_ONS),
        "packages": len(PACKAGES),
        "promos": len(PROMO_CODES),
    }
