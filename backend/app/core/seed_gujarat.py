"""
Idempotent All-Gujarat enterprise ERP dataset seeder for ERP.APsolutions.

Populates Company Gujarat HQ settings, regional Gujarat warehouses, industrial product
categories & units, 26 Gujarat customers across 24+ cities/districts, 16 Gujarat GIDC
suppliers, 24 GST-ready products, multi-warehouse stock transfers, Purchase workflow
(Requisition -> PO -> GRN -> Purchase Bill -> Return -> Supplier Payment), Sales &
Billing workflow (Quotation -> SO -> Delivery Challan -> Tax Invoice -> Return -> Receipt),
balanced Double-Entry Accounting journals, and live operational notifications.

Usage:
    python -m app.core.seed_gujarat
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.seed import seed_company_defaults, seed_initial_data
from app.models.accounting import Account, JournalEntry
from app.models.core import Company, User
from app.models.inventory import InventoryTransaction, Product, ProductCategory, Unit, Warehouse
from app.models.parties import Customer, Supplier
from app.models.sales import Invoice
from app.schemas.inventory import StockTransferCreateRequest, TransferItemInput
from app.schemas.trade import (
    CustomerPaymentCreateRequest,
    DeliveryChallanCreateRequest,
    DeliveryChallanItemInput,
    GrnCreateRequest,
    GrnItemInput,
    PurchaseInvoiceCreateRequest,
    PurchaseOrderCreateRequest,
    PurchaseRequisitionCreateRequest,
    PurchaseRequisitionItemInput,
    PurchaseReturnCreateRequest,
    ReturnLineInput,
    SalesInvoiceCreateRequest,
    SalesOrderCreateRequest,
    SalesQuotationCreateRequest,
    SalesReturnCreateRequest,
    SupplierPaymentCreateRequest,
    TradeLineItemInput,
)
from app.services.accounting_helper import get_account_by_code, post_balanced_journal_entry
from app.services.inventory_service import execute_stock_transfer
from app.services.notification_service import scan_live_notifications
from app.services.purchase_service import (
    approve_purchase_order,
    approve_purchase_requisition,
    create_goods_receipt,
    create_purchase_invoice,
    create_purchase_order,
    create_purchase_requisition,
    create_purchase_return,
    record_supplier_payment,
)
from app.services.sales_service import (
    confirm_sales_order,
    create_delivery_challan,
    create_sales_invoice,
    create_sales_order,
    create_sales_quotation,
    create_sales_return,
    record_customer_payment,
)

GJ_MARKER = "[GJ-SEED]"

# 8 Regional Warehouses spanning Central, South, Saurashtra, North & Kutch regions of Gujarat
GUJARAT_WAREHOUSES = [
    ("MAIN", "Ahmedabad Central Hub", "Plot 412, Sarkhej-Bavla Logistics Park", "Ahmedabad", "Gujarat", True),
    ("SRT-GIDC", "Surat Textile & Industrial Hub", "Plot 88, Sachin GIDC Phase-II", "Surat", "Gujarat", False),
    ("BRC-MAK", "Vadodara Engg & Chem Depot", "Shed C-14, Makarpura GIDC Estate", "Vadodara", "Gujarat", False),
    ("RJT-MET", "Rajkot Saurashtra Dispatch Hub", "Survey 215, Metoda GIDC Gate-2", "Rajkot", "Gujarat", False),
    ("MRB-CER", "Morbi Ceramic & Vitrified Yard", "8-A National Highway, Trajpar Char Rasta", "Morbi", "Gujarat", False),
    ("KUT-MUN", "Kutch Port & Kandla Warehouse", "Plot 19, Kandla SEZ Link Road", "Gandhidham", "Gujarat", False),
    ("BHV-ALG", "Bhavnagar Coastal Hub", "Plot 63, Chitra GIDC Industrial Area", "Bhavnagar", "Gujarat", False),
    ("VAP-GIDC", "Vapi Polymer & Packaging Depot", "Plot 109, GIDC Phase-III", "Vapi", "Gujarat", False),
]

GUJARAT_EXTRA_UNITS = [
    ("Meters", "MTR", True),
    ("Bags", "BAG", False),
    ("Sets", "SET", False),
]

GUJARAT_CATEGORIES = [
    ("CERAMIC", "Ceramics & Sanitaryware", "Vitrified tiles, sanitaryware, and tile adhesives from Morbi zone"),
    ("TEXTILE", "Textiles & Technical Yarns", "Cotton grey fabric, denim, and polyester FDY yarn from Surat/Ahmedabad"),
    ("ENGG", "Brass, Bearings & Hardware", "Jamnagar brass fittings, Rajkot pumps, and CNC ball bearings"),
    ("CHEM", "Industrial Chemicals & Polymers", "PVC resin, caustic soda flakes, and specialty industrial solvents"),
    ("SOLAR", "Solar & Electrical Switchgear", "Mono-PERC solar modules, hybrid inverters, and LT switchgear"),
    ("AGRO", "Dairy & Agri Machinery", "Stainless steel milk cans, drip irrigation laterals, and agro cutters"),
    ("PACK", "Pharma & Corrugated Packaging", "5-ply Kraft cartons, LLDPE stretch film, and HDPE drums"),
    ("STEEL", "Structural Steel & Pipes", "MS angles, uPVC SWR drainage pipes, and SS 304 sheets"),
]

# 26 Customers across every major Gujarat city and district (state_code = 24)
# (code, name, contact_person, mobile, email, gstin, address, city, postal_code, credit_limit)
GUJARAT_CUSTOMERS = [
    ("GJ-CUST-001", "Sabarmati Trade Links Pvt. Ltd.", "Jignesh Patel", "+91-9825011001", "accounts@sabarmatitrade.in", "24AABCS1429B1Z5", "401 Relief Arcade, Ashram Road", "Ahmedabad", "380009", Decimal("2500000.00")),
    ("GJ-CUST-002", "Tapi Diamond & Textile Mart", "Krunal Desai", "+91-9825111002", "billing@tapitextiles.in", "24AABCT2841C1Z2", "205 Ring Road Textile Market", "Surat", "395003", Decimal("2000000.00")),
    ("GJ-CUST-003", "Sayaji Industrial Distributors", "Hitesh Amin", "+91-9825211003", "procure@sayajidist.in", "24AAACS3910D1Z8", "12 Alkapuri Commercial Complex", "Vadodara", "390005", Decimal("1800000.00")),
    ("GJ-CUST-004", "Kathiawar Engineering Works", "Prakash Jadeja", "+91-9825311004", "orders@kathiawarengg.in", "24AABCK4721E1Z4", "88 Dhebar Road Industrial Market", "Rajkot", "360002", Decimal("1500000.00")),
    ("GJ-CUST-005", "GIFT FinTech & Infra Supplies LLP", "Neha Trivedi", "+91-9825411005", "finance@giftinfra.in", "24AAFFG5182F1Z1", "Tower 2, GIFT SEZ, Sector 11", "Gandhinagar", "382355", Decimal("2200000.00")),
    ("GJ-CUST-006", "Gopnath Steels & Foundry Buyers", "Bhavesh Gohil", "+91-9825511006", "purchase@gopnathsteel.in", "24AABCG6293G1Z9", "34 Kalanala Commercial Plaza", "Bhavnagar", "364001", Decimal("1400000.00")),
    ("GJ-CUST-007", "Brass City Precision Retail", "Milan Zala", "+91-9825611007", "milan@brasscity.in", "24AAACB7344H1Z6", "19 Digvijay Plot, Brass Market", "Jamnagar", "361005", Decimal("1200000.00")),
    ("GJ-CUST-008", "Girnar Agro & Hardware Agencies", "Rajesh Sorathiya", "+91-9825711008", "girnar.agro@gmail.com", "24AABCG8123J1Z3", "104 MG Road, Kalva Chowk", "Junagadh", "362001", Decimal("900000.00")),
    ("GJ-CUST-009", "Charotar Dairy & Cold-Chain Systems", "Kiranbhai Patel", "+91-9825811009", "kiran@charotardairy.in", "24AAACC9432K1Z7", "7 Station Road, Near Amul Dairy", "Anand", "388001", Decimal("1600000.00")),
    ("GJ-CUST-010", "Dudhsagar Agri-Tech Distributors", "Mahesh Chaudhary", "+91-9825911010", "mahesh@dudhsagaragri.in", "24AABCD1190L1Z2", "22 Modhera Cross Road", "Mehsana", "384002", Decimal("1100000.00")),
    ("GJ-CUST-011", "Wankaner Ceramic Export House", "Suresh Kaila", "+91-9879011011", "exports@wankanerceramics.in", "24AAACW2231M1Z5", "Plot 5, Sanala Road Tile Plaza", "Morbi", "363641", Decimal("2000000.00")),
    ("GJ-CUST-012", "Narmada Chemical Supply Syndicate", "Deepak Mistry", "+91-9879111012", "sales@narmadachem.in", "24AABCN3342N1Z8", "18 Panchbatti Circle", "Bharuch", "392001", Decimal("1500000.00")),
    ("GJ-CUST-013", "Golden Corridor Packaging Traders", "Viral Tailor", "+91-9879211013", "viral@goldencorridor.in", "24AAACG4453P1Z1", "54 Valia Road, GIDC Junction", "Ankleshwar", "393002", Decimal("1200000.00")),
    ("GJ-CUST-014", "Daman-Ganga Pharma & Retail Hub", "Sanjay Bhandari", "+91-9879311014", "orders@damangangahub.in", "24AABCD5564Q1Z4", "112 Gunjan Cross Road, NH-48", "Vapi", "396191", Decimal("1400000.00")),
    ("GJ-CUST-015", "Poorna Agro & Mill Stores", "Yogesh Naik", "+91-9879411015", "poornamill@yahoo.in", "24AABCP6675R1Z9", "31 Fuwara Station Road", "Navsari", "396445", Decimal("850000.00")),
    ("GJ-CUST-016", "Atul Valley Hardware Emporium", "Chetan Desai", "+91-9879511016", "chetan@atulhardware.in", "24AAACA7786S1Z2", "9 Halar Road, Near Tower", "Valsad", "396001", Decimal("800000.00")),
    ("GJ-CUST-017", "Bhujodi BuildMart & Crafts Co.", "Harish Thakkar", "+91-9879611017", "harish@bhujodibuild.in", "24AABCB8897T1Z6", "45 Station Road, Jubilee Circle", "Bhuj", "370001", Decimal("1000000.00")),
    ("GJ-CUST-018", "Kandla Port Freight & Equipments", "Nitin Bhanushali", "+91-9879711018", "fleet@kandlafreight.in", "24AAACK9908U1Z3", "Plot 74, Sector 8, Tagore Road", "Gandhidham", "370201", Decimal("1900000.00")),
    ("GJ-CUST-019", "Jhalawad Cotton & Ginning Merchants", "Kishore Parmar", "+91-9879811019", "cotton@jhalawadgin.in", "24AABCJ1019V1Z7", "62 Jawahar Chowk Road", "Surendranagar", "363001", Decimal("950000.00")),
    ("GJ-CUST-020", "Sudama Coastal Marine Supplies", "Vikas Modhwadia", "+91-9879911020", "vikas@sudamamarine.in", "24AABCS2120W1Z4", "14MG Road, Sudama Chowk", "Porbandar", "360575", Decimal("750000.00")),
    ("GJ-CUST-021", "Patan Patola Textile Wholesalers", "Ankit Modi", "+91-9925011021", "ankit@patanpatola.in", "24AABCP3231X1Z8", "28 Subhash Chowk Market", "Patan", "384265", Decimal("900000.00")),
    ("GJ-CUST-022", "Banas Infra & Marble Associates", "Dinesh Prajapati", "+91-9925111022", "banasinfra@gmail.com", "24AAACB4342Y1Z1", "110 Abu Highway Road", "Palanpur", "385001", Decimal("1100000.00")),
    ("GJ-CUST-023", "Sabar Ceramics & Solar Centre", "Parag Raval", "+91-9925211023", "parag@sabarceramics.in", "24AABCS5453Z1Z5", "39 Sahakari Jin Cross Road", "Himatnagar", "383001", Decimal("1000000.00")),
    ("GJ-CUST-024", "Panchmahal Quarry & Pipe Mart", "Imran Shaikh", "+91-9925311024", "imran@panchmahalpipes.in", "24AABCP6564A1Z9", "71 Dahod Road Bypass", "Godhra", "389001", Decimal("850000.00")),
    ("GJ-CUST-025", "Somnath Cold Storage Traders", "Ramesh Chudasama", "+91-9925411025", "ramesh@somnathcold.in", "24AABCS7675B1Z2", "16 Prabhas Patan Highway", "Veraval", "362265", Decimal("950000.00")),
    ("GJ-CUST-026", "Shetrunji Farm & Pump Retailers", "Bharat Radadiya", "+91-9925511026", "bharat@shetrunjipumps.in", "24AABCS8786C1Z6", "48 Lathi Road Market Yard", "Amreli", "365601", Decimal("800000.00")),
]

# 16 Industrial/GIDC Suppliers across Gujarat
# (code, name, contact_person, mobile, email, gstin, address, city, postal_code, payment_terms, days)
GUJARAT_SUPPLIERS = [
    ("GJ-SUP-001", "Karnavati Polymer & Pipe Works", "Sandeep Shah", "+91-9898012001", "dispatch@karnavatipoly.in", "24AAACK1101A1Z5", "Plot 214, Phase-II, Vatva GIDC", "Ahmedabad", "382445", "Net 30", 30),
    ("GJ-SUP-002", "Sanand Auto & CNC Assemblies", "Gaurav Vaghela", "+91-9898012002", "sales@sanandcnc.in", "24AABCS1102B1Z8", "Plot B-12, BOL Industrial Estate, Sanand", "Ahmedabad", "382110", "Net 30", 30),
    ("GJ-SUP-003", "Hazira Heavy Fabrication & Steel Corp", "Ashwin Kapadia", "+91-9898012003", "orders@hazirasteel.in", "24AAACH1103C1Z2", "Block 7, Hazira Port Road", "Surat", "394270", "Net 45", 45),
    ("GJ-SUP-004", "Pandesara Synthetic Yarns Pvt. Ltd.", "Mukesh Jariwala", "+91-9898012004", "yarn@pandesarasynth.in", "24AABCP1104D1Z9", "Plot 309, Pandesara GIDC", "Surat", "394221", "Net 30", 30),
    ("GJ-SUP-005", "Nandesari Specialty Chemicals Ltd.", "Rakesh Bhatt", "+91-9898012005", "supply@nandesari.in", "24AAACN1105E1Z4", "Plot 118, Nandesari GIDC", "Vadodara", "391340", "Net 30", 30),
    ("GJ-SUP-006", "Savli Switchgear & Solar Pvt. Ltd.", "Tarun Pandya", "+91-9898012006", "solar@savliswitch.in", "24AABCS1106F1Z1", "Plot 44, Savli Biotech & Engg GIDC", "Vadodara", "391775", "Net 30", 30),
    ("GJ-SUP-007", "Shapar Precision Bearings & Pumps", "Ketan Dholakia", "+91-9898012007", "export@shaparpumps.in", "24AABCS1107G1Z6", "Survey 89, Shapar-Veraval GIDC", "Rajkot", "360024", "Net 15", 15),
    ("GJ-SUP-008", "Morbi Vitrified Tile Manufacturers LLP", "Nilesh Aghara", "+91-9898012008", "dispatch@morbivitrified.in", "24AAFCM1108H1Z3", "Km 7, Jetpar Road Ceramic Zone", "Morbi", "363642", "Net 30", 30),
    ("GJ-SUP-009", "Dared Brass Fasteners & Valves Co.", "Piyush Karia", "+91-9898012009", "brass@daredvalves.in", "24AABCD1109J1Z7", "Plot 512, Phase-III, Dared GIDC", "Jamnagar", "361004", "Net 15", 15),
    ("GJ-SUP-010", "Sihor Rolling & Castings Mill", "Vijay Makwana", "+91-9898012010", "mill@sihorcastings.in", "24AABCS1110K1Z2", "Plot 15, GIDC Estate, Sihor", "Bhavnagar", "364240", "Net 30", 30),
    ("GJ-SUP-011", "Ankleshwar Pharma Packaging Ind.", "Harshad Rana", "+91-9898012011", "sales@ankleshwarpack.in", "24AAACA1111L1Z9", "Plot 601, Phase-IV GIDC", "Ankleshwar", "393002", "Net 30", 30),
    ("GJ-SUP-012", "Vapi Corrugated Box & Kraft Co.", "Kishore Tandel", "+91-9898012012", "kraft@vapiboxes.in", "24AABCV1112M1Z5", "Plot 92, II Phase GIDC", "Vapi", "396195", "Net 15", 15),
    ("GJ-SUP-013", "Mundra Solar & Battery Components", "Chirag Thacker", "+91-9898012013", "trade@mundrasolar.in", "24AAACM1113N1Z8", "Zone 3, Mundra Port SEZ", "Gandhidham", "370421", "Net 45", 45),
    ("GJ-SUP-014", "North Gujarat Hydraulic Tools Co.", "Bipin Patel", "+91-9898012014", "sales@nghydraulic.in", "24AABCN1114P1Z1", "Plot 27, Becharaji Auto Industrial Park", "Mehsana", "384210", "Net 30", 30),
    ("GJ-SUP-015", "VU Nagar Stainless Dairy Vessels", "Shailesh Amin", "+91-9898012015", "dairy@vudairy.in", "24AABCV1115Q1Z4", "Plot 83, Vitthal Udyognagar GIDC", "Anand", "388121", "Net 30", 30),
    ("GJ-SUP-016", "Dahej Industrial Resins & Solvents", "Rohan Parmar", "+91-9898012016", "resins@dahejchem.in", "24AABCD1116R1Z9", "Plot D-42, PCPIR Dahej SEZ", "Bharuch", "392130", "Net 45", 45),
]

# 24 Industrial Products matching Gujarat's manufacturing & trading corridors
# (code, name, sku, hsn, cat_code, brand, unit_short, wh_code, purchase_price, selling_price, gst_rate, min_stock, track_batch, track_expiry)
GUJARAT_PRODUCTS = [
    ("GJ-PRD-001", "Double Charge Vitrified Tiles 800x800mm", "GJ-VTR-800", "69072100", "CERAMIC", "MorbiGranito", "BOX", "MRB-CER", Decimal("720.00"), Decimal("1080.00"), Decimal("18.00"), Decimal("25.0000"), False, False),
    ("GJ-PRD-002", "One-Piece Ceramic Water Closet Rimless", "GJ-SAN-COM", "69101000", "CERAMIC", "SaurashtraBath", "PCS", "MRB-CER", Decimal("3400.00"), Decimal("5200.00"), Decimal("18.00"), Decimal("10.0000"), False, False),
    ("GJ-PRD-003", "Polymer Modified Tile Adhesive 20kg", "GJ-ADH-20K", "38245090", "CERAMIC", "MorbiFix", "BAG", "MAIN", Decimal("290.00"), Decimal("460.00"), Decimal("18.00"), Decimal("30.0000"), True, True),
    ("GJ-PRD-004", "Combed Cotton Grey Shirting 60s", "GJ-CTN-60S", "52081290", "TEXTILE", "SabarmatiWeave", "MTR", "MAIN", Decimal("98.00"), Decimal("145.00"), Decimal("5.00"), Decimal("100.0000"), False, False),
    ("GJ-PRD-005", "12oz Indigo Stretch Denim Fabric", "GJ-DEN-12Z", "52094200", "TEXTILE", "AhmedabadDenim", "MTR", "MAIN", Decimal("165.00"), Decimal("240.00"), Decimal("5.00"), Decimal("80.0000"), False, False),
    ("GJ-PRD-006", "Polyester FDY Yarn 150D/48F", "GJ-PLY-FDY", "54024700", "TEXTILE", "SuratSpin", "KG", "SRT-GIDC", Decimal("122.00"), Decimal("178.00"), Decimal("12.00"), Decimal("60.0000"), True, False),
    ("GJ-PRD-007", "CNC Brass Hex Compression Elbow 1/2\"", "GJ-BRS-CON", "74122019", "ENGG", "JamnagarBrass", "NOS", "RJT-MET", Decimal("85.00"), Decimal("138.00"), Decimal("18.00"), Decimal("50.0000"), False, False),
    ("GJ-PRD-008", "3HP Submersible Borewell Pump SS304", "GJ-PMP-3HP", "84137010", "ENGG", "RajkotFlow", "SET", "RJT-MET", Decimal("11200.00"), Decimal("15800.00"), Decimal("18.00"), Decimal("8.0000"), False, False),
    ("GJ-PRD-009", "Deep Groove Ball Bearing 6205-2RS", "GJ-BRG-6205", "84821011", "ENGG", "ShaparMotion", "NOS", "RJT-MET", Decimal("140.00"), Decimal("225.00"), Decimal("18.00"), Decimal("40.0000"), False, False),
    ("GJ-PRD-010", "PVC Suspension Resin Grade K-67", "GJ-PVC-K67", "39041020", "CHEM", "DahejPolymers", "KG", "BRC-MAK", Decimal("82.00"), Decimal("118.00"), Decimal("18.00"), Decimal("100.0000"), True, True),
    ("GJ-PRD-011", "Caustic Soda Flakes 99% Industrial", "GJ-CAUS-FLK", "28151110", "CHEM", "BharuchAlkali", "BAG", "BRC-MAK", Decimal("2100.00"), Decimal("2850.00"), Decimal("18.00"), Decimal("20.0000"), True, True),
    ("GJ-PRD-012", "Polyaluminium Chloride Coagulant 50kg", "GJ-PAC-SOL", "28273200", "CHEM", "NandesariChem", "BAG", "BRC-MAK", Decimal("950.00"), Decimal("1380.00"), Decimal("18.00"), Decimal("15.0000"), True, True),
    ("GJ-PRD-013", "Mono-PERC Half-Cut Solar Panel 550W", "GJ-SLR-550", "85414300", "SOLAR", "KutchSun", "PCS", "KUT-MUN", Decimal("10500.00"), Decimal("14400.00"), Decimal("12.00"), Decimal("12.0000"), False, False),
    ("GJ-PRD-014", "10kW Three-Phase On-Grid Solar Inverter", "GJ-INV-10K", "85044090", "SOLAR", "SavliPower", "NOS", "MAIN", Decimal("42000.00"), Decimal("56500.00"), Decimal("18.00"), Decimal("4.0000"), False, False),
    ("GJ-PRD-015", "63A 4-Pole Industrial MCB C-Curve", "GJ-MCB-4P", "85362030", "SOLAR", "SavliPower", "NOS", "BRC-MAK", Decimal("680.00"), Decimal("1020.00"), Decimal("18.00"), Decimal("25.0000"), False, False),
    ("GJ-PRD-016", "SS-304 Lockable Milk Can 40 Litre", "GJ-MLK-CAN", "73101010", "AGRO", "CharotarDairy", "NOS", "MAIN", Decimal("3200.00"), Decimal("4550.00"), Decimal("12.00"), Decimal("10.0000"), False, False),
    ("GJ-PRD-017", "16mm Inline Drip Irrigation Lateral 500m", "GJ-DRP-16M", "39173290", "AGRO", "BanasAgri", "BOX", "MAIN", Decimal("2400.00"), Decimal("3350.00"), Decimal("12.00"), Decimal("20.0000"), False, False),
    ("GJ-PRD-018", "3HP Heavy Duty Chaff Cutter Machine", "GJ-CHAF-CUT", "84368090", "AGRO", "MehsanaAgro", "SET", "RJT-MET", Decimal("13800.00"), Decimal("18900.00"), Decimal("12.00"), Decimal("5.0000"), False, False),
    ("GJ-PRD-019", "5-Ply Heavy Duty Kraft Export Carton", "GJ-BOX-5PY", "48191010", "PACK", "VapiKraft", "NOS", "VAP-GIDC", Decimal("54.00"), Decimal("82.00"), Decimal("18.00"), Decimal("150.0000"), False, False),
    ("GJ-PRD-020", "LLDPE Machine Grade Stretch Wrap 23mu", "GJ-STR-WRP", "39201099", "PACK", "AnkleshwarPack", "BOX", "VAP-GIDC", Decimal("1850.00"), Decimal("2600.00"), Decimal("18.00"), Decimal("15.0000"), True, True),
    ("GJ-PRD-021", "HDPE Narrow-Mouth Chemical Drum 50L", "GJ-HDPE-50L", "39239090", "PACK", "VapiPolymer", "NOS", "VAP-GIDC", Decimal("410.00"), Decimal("595.00"), Decimal("18.00"), Decimal("30.0000"), False, False),
    ("GJ-PRD-022", "Structural MS Angle 50x50x6mm (6m)", "GJ-MS-ANG", "72162100", "STEEL", "SihorSteel", "PCS", "BHV-ALG", Decimal("1650.00"), Decimal("2240.00"), Decimal("18.00"), Decimal("20.0000"), False, False),
    ("GJ-PRD-023", "uPVC SWR Pipe 110mm Ring-Fit (3m)", "GJ-UPV-110", "39172390", "STEEL", "KarnavatiPipe", "PCS", "MAIN", Decimal("480.00"), Decimal("720.00"), Decimal("18.00"), Decimal("30.0000"), False, False),
    ("GJ-PRD-024", "SS-304 Cold Rolled Industrial Sheet 2mm", "GJ-SS-304S", "72193390", "STEEL", "HaziraSteels", "KG", "SRT-GIDC", Decimal("225.00"), Decimal("310.00"), Decimal("18.00"), Decimal("50.0000"), False, False),
]


def _ensure_gujarat_company(db: Session, company_code: str) -> Company:
    company = db.scalar(select(Company).where(Company.code == company_code.upper(), Company.deleted_at.is_(None)))
    if not company:
        company = Company(code=company_code.upper(), name="AP Solutions Gujarat Enterprise Pvt. Ltd.", is_active=True)
        db.add(company)
        db.flush()
    company.name = "AP Solutions Enterprise Pvt. Ltd."
    company.city = "Ahmedabad"
    company.state = "Gujarat"
    company.state_code = "24"
    company.country = "India"
    company.postal_code = "380015"
    company.gst_number = company.gst_number or "24AABCA4512H1Z8"
    company.pan_number = company.pan_number or "AABCA4512H"
    company.email = company.email or "care@apsolutions.in"
    company.contact_number = company.contact_number or "+91-79-4008-9200"
    company.address = company.address or "304 Titanium City Centre, 100 Ft Anand Nagar Rd, Prahlad Nagar, Ahmedabad"
    db.flush()
    seed_company_defaults(db, company.id)
    return company


def _ensure_warehouses(db: Session, company_id: int) -> dict[str, Warehouse]:
    wh_map: dict[str, Warehouse] = {}
    for code, name, addr, city, state, is_default in GUJARAT_WAREHOUSES:
        wh = db.scalar(select(Warehouse).where(Warehouse.company_id == company_id, Warehouse.code == code))
        if not wh:
            wh = Warehouse(
                company_id=company_id,
                code=code,
                name=name,
                address=addr,
                city=city,
                state=state,
                is_default=is_default,
                is_active=True,
            )
            db.add(wh)
            db.flush()
        else:
            wh.name = name
            wh.address = addr
            wh.city = city
            wh.state = state
            wh.is_default = is_default
            wh.is_active = True
        wh_map[code] = wh
    return wh_map


def _ensure_units_and_categories(
    db: Session, company_id: int
) -> tuple[dict[str, Unit], dict[str, ProductCategory]]:
    for name, short_name, allow_dec in GUJARAT_EXTRA_UNITS:
        if not db.scalar(select(Unit).where(Unit.company_id == company_id, Unit.short_name == short_name)):
            db.add(Unit(company_id=company_id, name=name, short_name=short_name, allow_decimal=allow_dec))
    db.flush()

    units = {
        u.short_name: u
        for u in db.scalars(select(Unit).where(Unit.company_id == company_id, Unit.deleted_at.is_(None))).all()
    }
    cats: dict[str, ProductCategory] = {}
    for code, name, desc in GUJARAT_CATEGORIES:
        cat = db.scalar(select(ProductCategory).where(ProductCategory.company_id == company_id, ProductCategory.code == code))
        if not cat:
            cat = ProductCategory(company_id=company_id, code=code, name=name, description=desc, is_active=True)
            db.add(cat)
            db.flush()
        cats[code] = cat
    return units, cats


def _ensure_customers(db: Session, company_id: int, user_id: int) -> dict[str, Customer]:
    cust_map: dict[str, Customer] = {}
    for code, name, contact, mobile, email, gstin, addr, city, pin, credit_limit in GUJARAT_CUSTOMERS:
        cust = db.scalar(select(Customer).where(Customer.company_id == company_id, Customer.customer_code == code))
        if not cust:
            cust = Customer(
                company_id=company_id,
                customer_code=code,
                name=name,
                contact_person=contact,
                mobile=mobile,
                email=email,
                gst_number=gstin,
                pan_number=gstin[2:12],
                billing_address=f"{addr}, {city} - {pin}, Gujarat",
                shipping_address=f"{addr}, {city} - {pin}, Gujarat",
                city=city,
                state="Gujarat",
                state_code="24",
                country="India",
                postal_code=pin,
                credit_limit=credit_limit,
                opening_balance=Decimal("0.00"),
                current_balance=Decimal("0.00"),
                status="ACTIVE",
                created_by=user_id,
            )
            db.add(cust)
            db.flush()
        cust_map[code] = cust
    return cust_map


def _ensure_suppliers(db: Session, company_id: int, user_id: int) -> dict[str, Supplier]:
    supp_map: dict[str, Supplier] = {}
    for code, name, contact, mobile, email, gstin, addr, city, pin, terms, days in GUJARAT_SUPPLIERS:
        supp = db.scalar(select(Supplier).where(Supplier.company_id == company_id, Supplier.supplier_code == code))
        if not supp:
            supp = Supplier(
                company_id=company_id,
                supplier_code=code,
                name=name,
                contact_person=contact,
                mobile=mobile,
                email=email,
                gst_number=gstin,
                pan_number=gstin[2:12],
                address=f"{addr}, {city} - {pin}, Gujarat",
                city=city,
                state="Gujarat",
                state_code="24",
                country="India",
                postal_code=pin,
                opening_balance=Decimal("0.00"),
                current_balance=Decimal("0.00"),
                payment_terms=terms,
                payment_terms_days=days,
                status="ACTIVE",
                created_by=user_id,
            )
            db.add(supp)
            db.flush()
        supp_map[code] = supp
    return supp_map


def _ensure_products(
    db: Session,
    company_id: int,
    categories: dict[str, ProductCategory],
    units: dict[str, Unit],
    warehouses: dict[str, Warehouse],
) -> dict[str, Product]:
    prod_map: dict[str, Product] = {}
    for (
        pcode,
        name,
        sku,
        hsn,
        cat_code,
        brand,
        unit_short,
        wh_code,
        buy_p,
        sell_p,
        gst_rate,
        min_stock,
        track_batch,
        track_expiry,
    ) in GUJARAT_PRODUCTS:
        prod = db.scalar(select(Product).where(Product.company_id == company_id, Product.sku == sku))
        if not prod:
            prod = Product(
                company_id=company_id,
                product_code=pcode,
                name=name,
                sku=sku,
                hsn_sac_code=hsn,
                category_id=categories[cat_code].id,
                brand=brand,
                unit_id=units[unit_short].id,
                default_warehouse_id=warehouses[wh_code].id,
                purchase_price=buy_p,
                selling_price=sell_p,
                gst_rate=gst_rate,
                opening_stock=Decimal("0.0000"),
                min_stock_level=min_stock,
                track_batch=track_batch,
                track_expiry=track_expiry,
                description=f"Gujarat industrial catalog item ({brand}, HSN {hsn})",
                status="ACTIVE",
            )
            db.add(prod)
            db.flush()
            prod.barcode = f"AP24{prod.id:08d}"
        prod_map[sku] = prod
    db.commit()
    return prod_map


def _ensure_opening_capital(db: Session, company_id: int, user_id: int, capital_date: date) -> None:
    bank = get_account_by_code(db, company_id, "1010")
    cash = get_account_by_code(db, company_id, "1001")
    equity = get_account_by_code(db, company_id, "3000")
    existing = db.scalar(
        select(JournalEntry).where(
            JournalEntry.company_id == company_id,
            JournalEntry.reference_type == "GJ_OPENING_CAPITAL",
        )
    )
    if existing:
        return
    post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=capital_date,
        voucher_type="JOURNAL",
        narration=f"{GJ_MARKER} Opening Working Capital & Gujarat Hub Float",
        reference_type="GJ_OPENING_CAPITAL",
        reference_id=company_id,
        created_by=user_id,
        lines=[
            {"account_id": bank.id, "debit": Decimal("25000000.00"), "credit": Decimal("0.00"), "description": "Bank working capital"},
            {"account_id": cash.id, "debit": Decimal("500000.00"), "credit": Decimal("0.00"), "description": "Branch petty cash float"},
            {"account_id": equity.id, "debit": Decimal("0.00"), "credit": Decimal("25500000.00"), "description": "Owner capital infusion"},
        ],
    )
    db.commit()


def _seed_gujarat_transactions(
    db: Session,
    company_id: int,
    user_id: int,
    customers: dict[str, Customer],
    suppliers: dict[str, Supplier],
    products: dict[str, Product],
    warehouses: dict[str, Warehouse],
) -> bool:
    already = db.scalar(
        select(func.count(Invoice.id)).where(
            Invoice.company_id == company_id,
            Invoice.notes.ilike(f"%{GJ_MARKER}%"),
        )
    )
    if (already or 0) > 0:
        return False

    today = date.today()
    last_month_end = today.replace(day=1) - timedelta(days=1)
    d_last_mo_1 = last_month_end.replace(day=min(12, last_month_end.day))
    d_last_mo_2 = last_month_end.replace(day=min(22, last_month_end.day))
    d_25_ago = today - timedelta(days=25)
    d_10_ago = today - timedelta(days=10)
    d_5_ago = today - timedelta(days=5)
    d_2_ago = today - timedelta(days=2)
    d_yest = today - timedelta(days=1)

    _ensure_opening_capital(db, company_id, user_id, min(d_last_mo_1, date(today.year, today.month, 1)))

    # 1. Purchase Requisitions (4: 3 approved + converted, 1 pending approval)
    pr_specs = [
        (d_last_mo_1, "GJ-VTR-800", Decimal("180"), "Morbi Ceramic Q3 Restock"),
        (d_last_mo_1, "GJ-SLR-550", Decimal("90"), "Kutch Solar Dispatch Lot"),
        (d_10_ago, "GJ-CTN-60S", Decimal("900"), "Ahmedabad Textile Seasonal Lot"),
    ]
    pr_ids: list[int] = []
    for pdate, sku, qty, note in pr_specs:
        pr = create_purchase_requisition(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=PurchaseRequisitionCreateRequest(
                requisition_date=pdate,
                required_by_date=pdate + timedelta(days=7),
                notes=f"{GJ_MARKER} {note}",
                items=[PurchaseRequisitionItemInput(product_id=products[sku].id, quantity=qty, estimated_price=products[sku].purchase_price)],
            ),
        )
        approve_purchase_requisition(db, company_id=company_id, user_id=user_id, req_id=pr.id, approve=True)
        pr_ids.append(pr.id)

    create_purchase_requisition(
        db,
        company_id=company_id,
        user_id=user_id,
        payload=PurchaseRequisitionCreateRequest(
            requisition_date=today,
            required_by_date=today + timedelta(days=5),
            notes=f"{GJ_MARKER} Emergency Bhavnagar Steel Replenishment",
            items=[PurchaseRequisitionItemInput(product_id=products["GJ-MS-ANG"].id, quantity=Decimal("80"), estimated_price=products["GJ-MS-ANG"].purchase_price)],
        ),
    )

    # 2. Full Purchase Workflow: PO -> Approve -> GRN (stock into all 8 Gujarat hubs) -> Purchase Bill
    # Each spec: (po_date, supp_code, wh_code, req_id, lines: [(sku, qty, batch, expiry)], pay_mode: FULL|PARTIAL|UNPAID)
    purchase_flows = [
        (
            d_last_mo_1,
            "GJ-SUP-008",
            "MRB-CER",
            pr_ids[0],
            [
                ("GJ-VTR-800", Decimal("220"), None, None),
                ("GJ-SAN-COM", Decimal("75"), None, None),
            ],
            "FULL",
        ),
        (
            d_last_mo_1,
            "GJ-SUP-013",
            "KUT-MUN",
            pr_ids[1],
            [
                ("GJ-SLR-550", Decimal("100"), None, None),
                ("GJ-INV-10K", Decimal("22"), None, None),
            ],
            "FULL",
        ),
        (
            d_last_mo_2,
            "GJ-SUP-001",
            "MAIN",
            pr_ids[2],
            [
                ("GJ-CTN-60S", Decimal("950"), None, None),
                ("GJ-DEN-12Z", Decimal("650"), None, None),
                ("GJ-UPV-110", Decimal("220"), None, None),
                ("GJ-ADH-20K", Decimal("180"), "B-MOR-26A", today + timedelta(days=240)),
                ("GJ-DRP-16M", Decimal("60"), None, None),
            ],
            "PARTIAL",
        ),
        (
            d_last_mo_2,
            "GJ-SUP-004",
            "SRT-GIDC",
            None,
            [
                ("GJ-PLY-FDY", Decimal("520"), "B-SRT-881", None),
                ("GJ-SS-304S", Decimal("450"), None, None),
            ],
            "FULL",
        ),
        (
            d_25_ago,
            "GJ-SUP-005",
            "BRC-MAK",
            None,
            [
                ("GJ-PVC-K67", Decimal("850"), "B-DAJ-501", today + timedelta(days=300)),
                ("GJ-CAUS-FLK", Decimal("150"), "B-BRC-19X", today + timedelta(days=18)),  # Near expiry alert showcase
                ("GJ-PAC-SOL", Decimal("140"), "B-NAN-202", today + timedelta(days=190)),
                ("GJ-MCB-4P", Decimal("90"), None, None),
            ],
            "PARTIAL",
        ),
        (
            d_10_ago,
            "GJ-SUP-007",
            "RJT-MET",
            None,
            [
                ("GJ-BRS-CON", Decimal("400"), None, None),
                ("GJ-PMP-3HP", Decimal("55"), None, None),
                ("GJ-BRG-6205", Decimal("320"), None, None),
                ("GJ-CHAF-CUT", Decimal("32"), None, None),
            ],
            "UNPAID",
        ),
        (
            d_5_ago,
            "GJ-SUP-012",
            "VAP-GIDC",
            None,
            [
                ("GJ-BOX-5PY", Decimal("1400"), None, None),
                ("GJ-STR-WRP", Decimal("110"), "B-ANK-904", today + timedelta(days=270)),
                ("GJ-HDPE-50L", Decimal("220"), None, None),
            ],
            "UNPAID",
        ),
        (
            d_2_ago,
            "GJ-SUP-010",
            "BHV-ALG",
            None,
            [
                ("GJ-MS-ANG", Decimal("160"), None, None),
                ("GJ-MLK-CAN", Decimal("70"), None, None),
            ],
            "UNPAID",
        ),
    ]

    created_bills: list[tuple] = []
    for idx, (po_date, sup_code, wh_code, req_id, lines, pay_mode) in enumerate(purchase_flows, start=1):
        supplier = suppliers[sup_code]
        wh = warehouses[wh_code]
        po = create_purchase_order(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=PurchaseOrderCreateRequest(
                po_date=po_date,
                expected_date=po_date + timedelta(days=3),
                supplier_id=supplier.id,
                warehouse_id=wh.id,
                requisition_id=req_id,
                notes=f"{GJ_MARKER} PO from {supplier.city} to {wh.city}",
                items=[
                    TradeLineItemInput(
                        product_id=products[sku].id,
                        quantity=qty,
                        unit_price=products[sku].purchase_price,
                        gst_rate=products[sku].gst_rate,
                    )
                    for sku, qty, _, _ in lines
                ],
            ),
        )
        approve_purchase_order(db, company_id=company_id, user_id=user_id, po_id=po.id)

        grn_items = []
        for po_item, (_, qty, batch_no, exp_dt) in zip(po.items, lines):
            grn_items.append(
                GrnItemInput(
                    purchase_item_id=po_item.id,
                    received_quantity=qty,
                    batch_number=batch_no,
                    expiry_date=exp_dt,
                )
            )
        grn = create_goods_receipt(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=GrnCreateRequest(
                receipt_date=po_date + timedelta(days=1),
                purchase_order_id=po.id,
                notes=f"{GJ_MARKER} Material received at {wh.name}",
                items=grn_items,
            ),
        )

        bill = create_purchase_invoice(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=PurchaseInvoiceCreateRequest(
                bill_date=po_date + timedelta(days=1),
                supplier_id=supplier.id,
                warehouse_id=wh.id,
                supplier_invoice_no=f"GJ-INV-{supplier.city[:3].upper()}-{100 + idx}",
                purchase_order_id=po.id,
                goods_receipt_id=grn.id,
                receive_stock=False,
                notes=f"{GJ_MARKER} Supplier bill ({supplier.city})",
                items=[
                    TradeLineItemInput(
                        product_id=products[sku].id,
                        quantity=qty,
                        unit_price=products[sku].purchase_price,
                        gst_rate=products[sku].gst_rate,
                    )
                    for sku, qty, _, _ in lines
                ],
            ),
        )
        created_bills.append((bill, supplier.id, pay_mode))

        if pay_mode == "FULL":
            record_supplier_payment(
                db,
                company_id=company_id,
                user_id=user_id,
                payload=SupplierPaymentCreateRequest(
                    payment_date=po_date + timedelta(days=4),
                    supplier_id=supplier.id,
                    purchase_invoice_id=bill.id,
                    payment_method="NEFT",
                    reference_number=f"UTR-GJ-P{idx:03d}",
                    amount=bill.grand_total,
                    notes=f"{GJ_MARKER} Full NEFT settlement",
                ),
            )
        elif pay_mode == "PARTIAL":
            part_amt = (bill.grand_total * Decimal("0.50")).quantize(Decimal("0.01"))
            record_supplier_payment(
                db,
                company_id=company_id,
                user_id=user_id,
                payload=SupplierPaymentCreateRequest(
                    payment_date=today - timedelta(days=2),
                    supplier_id=supplier.id,
                    purchase_invoice_id=bill.id,
                    payment_method="RTGS",
                    reference_number=f"UTR-GJ-PP{idx:03d}",
                    amount=part_amt,
                    notes=f"{GJ_MARKER} 50% advance milestone payment",
                ),
            )

    # Open PO pipeline (1 Approved awaiting GRN, 1 Pending Approval)
    po_wait = create_purchase_order(
        db,
        company_id=company_id,
        user_id=user_id,
        payload=PurchaseOrderCreateRequest(
            po_date=d_yest,
            expected_date=today + timedelta(days=3),
            supplier_id=suppliers["GJ-SUP-015"].id,
            warehouse_id=warehouses["MAIN"].id,
            notes=f"{GJ_MARKER} Anand Dairy Milk Can Restock (Awaiting GRN)",
            items=[TradeLineItemInput(product_id=products["GJ-MLK-CAN"].id, quantity=Decimal("40"), unit_price=products["GJ-MLK-CAN"].purchase_price)],
        ),
    )
    approve_purchase_order(db, company_id=company_id, user_id=user_id, po_id=po_wait.id)

    create_purchase_order(
        db,
        company_id=company_id,
        user_id=user_id,
        payload=PurchaseOrderCreateRequest(
            po_date=today,
            expected_date=today + timedelta(days=5),
            supplier_id=suppliers["GJ-SUP-009"].id,
            warehouse_id=warehouses["RJT-MET"].id,
            notes=f"{GJ_MARKER} Jamnagar Brass Fasteners (Pending Approval)",
            items=[TradeLineItemInput(product_id=products["GJ-BRS-CON"].id, quantity=Decimal("250"), unit_price=products["GJ-BRS-CON"].purchase_price)],
        ),
    )

    # 1 Purchase Return to Vapi Kraft Supplier (debit note)
    vapi_bill = created_bills[6][0]
    create_purchase_return(
        db,
        company_id=company_id,
        user_id=user_id,
        payload=PurchaseReturnCreateRequest(
            return_date=d_2_ago,
            supplier_id=suppliers["GJ-SUP-012"].id,
            warehouse_id=warehouses["VAP-GIDC"].id,
            purchase_invoice_id=vapi_bill.id,
            reason=f"{GJ_MARKER} Transit moisture damage on 25 corrugated cartons",
            items=[ReturnLineInput(product_id=products["GJ-BOX-5PY"].id, quantity=Decimal("25"), unit_price=products["GJ-BOX-5PY"].purchase_price, gst_rate=Decimal("18.00"))],
        ),
    )

    # 3. Inter-Warehouse Stock Transfers across Gujarat Hubs
    transfers = [
        (d_5_ago, "MRB-CER", "MAIN", [("GJ-VTR-800", Decimal("80")), ("GJ-SAN-COM", Decimal("25"))], "Morbi tiles stocked at Ahmedabad hub"),
        (d_5_ago, "MRB-CER", "SRT-GIDC", [("GJ-VTR-800", Decimal("60"))], "Morbi tiles transferred to South Gujarat Surat"),
        (d_2_ago, "KUT-MUN", "MAIN", [("GJ-SLR-550", Decimal("35")), ("GJ-INV-10K", Decimal("10"))], "Mundra solar panels & inverters transferred to Ahmedabad"),
        (d_2_ago, "BHV-ALG", "MAIN", [("GJ-MLK-CAN", Decimal("35"))], "Move dairy milk cans to Central Gujarat Hub"),
        (d_yest, "VAP-GIDC", "BRC-MAK", [("GJ-BOX-5PY", Decimal("400")), ("GJ-HDPE-50L", Decimal("75"))], "Vapi packaging moved to Vadodara"),
        (d_yest, "RJT-MET", "KUT-MUN", [("GJ-PMP-3HP", Decimal("18")), ("GJ-BRS-CON", Decimal("120"))], "Rajkot pumps positioned at Kutch port depot"),
    ]
    for tdate, src_code, dst_code, item_list, tnote in transfers:
        execute_stock_transfer(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=StockTransferCreateRequest(
                transfer_date=tdate,
                from_warehouse_id=warehouses[src_code].id,
                to_warehouse_id=warehouses[dst_code].id,
                notes=f"{GJ_MARKER} {tnote}",
                items=[TransferItemInput(product_id=products[sku].id, quantity=qty) for sku, qty in item_list],
            ),
        )

    # 4. Sales Quotations across Gujarat
    quo_specs = [
        (d_last_mo_1, "GJ-CUST-001", "GJ-CTN-60S", Decimal("200"), "Ahmedabad Textile Seasonal Quote"),
        (d_10_ago, "GJ-CUST-002", "GJ-VTR-800", Decimal("45"), "Surat Commercial Plaza Flooring Quote"),
        (d_5_ago, "GJ-CUST-018", "GJ-SLR-550", Decimal("30"), "Kandla SEZ Solar Rooftop Quote"),
        (d_2_ago, "GJ-CUST-009", "GJ-MLK-CAN", Decimal("20"), "Anand Milk Cooperative Container Quote"),
        (today, "GJ-CUST-017", "GJ-PMP-3HP", Decimal("10"), "Bhuj Borewell Irrigation Tender Quote"),
    ]
    quo_ids: list[int] = []
    for qdate, c_code, sku, qty, qnote in quo_specs:
        sq = create_sales_quotation(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=SalesQuotationCreateRequest(
                quotation_date=qdate,
                valid_until=qdate + timedelta(days=15),
                customer_id=customers[c_code].id,
                notes=f"{GJ_MARKER} {qnote}",
                items=[TradeLineItemInput(product_id=products[sku].id, quantity=qty, unit_price=products[sku].selling_price, gst_rate=products[sku].gst_rate)],
            ),
        )
        quo_ids.append(sq.id)

    # 5. Sales Orders + Delivery Challans + Sales Tax Invoices (Billing) all over Gujarat
    # (inv_date, due_date, cust_code, wh_code, items: [(sku, qty, disc_pct)], payment_method, pay_mode, use_dc, quo_id)
    sales_flows = [
        # Last month settled transactions (for Monthly / Profit & Loss trend charts)
        (d_last_mo_1, d_last_mo_1 + timedelta(days=15), "GJ-CUST-001", "MAIN", [("GJ-CTN-60S", Decimal("250"), Decimal("2")), ("GJ-DEN-12Z", Decimal("140"), Decimal("0"))], "NEFT", "FULL", False, quo_ids[0]),
        (d_last_mo_2, d_last_mo_2 + timedelta(days=15), "GJ-CUST-011", "MRB-CER", [("GJ-VTR-800", Decimal("50"), Decimal("3")), ("GJ-SAN-COM", Decimal("18"), Decimal("0"))], "RTGS", "FULL", False, None),
        (d_last_mo_2, d_last_mo_2 + timedelta(days=15), "GJ-CUST-002", "SRT-GIDC", [("GJ-PLY-FDY", Decimal("180"), Decimal("0")), ("GJ-SS-304S", Decimal("120"), Decimal("2"))], "BANK_TRANSFER", "FULL", False, None),

        # Overdue invoices (due_date < today) -> triggers real Overdue Receivables + Notification alerts!
        (d_25_ago, d_25_ago + timedelta(days=10), "GJ-CUST-012", "BRC-MAK", [("GJ-PVC-K67", Decimal("260"), Decimal("0")), ("GJ-PAC-SOL", Decimal("45"), Decimal("0"))], "CREDIT", "UNPAID", False, None),
        (d_25_ago + timedelta(days=2), d_25_ago + timedelta(days=12), "GJ-CUST-006", "BHV-ALG", [("GJ-MS-ANG", Decimal("75"), Decimal("0"))], "CREDIT", "PARTIAL", False, None),

        # This month / 10 days ago (with Delivery Challans + COGS synced)
        (d_10_ago, d_10_ago + timedelta(days=15), "GJ-CUST-003", "BRC-MAK", [("GJ-CAUS-FLK", Decimal("55"), Decimal("0")), ("GJ-MCB-4P", Decimal("68"), Decimal("0"))], "NEFT", "FULL", True, None),  # leaves MCB below min_stock=25 -> Low stock!
        (d_10_ago, d_10_ago + timedelta(days=15), "GJ-CUST-018", "KUT-MUN", [("GJ-SLR-550", Decimal("38"), Decimal("2"))], "RTGS", "FULL", True, quo_ids[2]),
        (d_5_ago, d_5_ago + timedelta(days=15), "GJ-CUST-004", "RJT-MET", [("GJ-PMP-3HP", Decimal("16"), Decimal("0")), ("GJ-BRS-CON", Decimal("140"), Decimal("0"))], "UPI", "FULL", False, None),
        (d_5_ago, d_5_ago + timedelta(days=15), "GJ-CUST-014", "VAP-GIDC", [("GJ-BOX-5PY", Decimal("420"), Decimal("5")), ("GJ-STR-WRP", Decimal("35"), Decimal("0"))], "NEFT", "PARTIAL", False, None),

        # Recent this week / yesterday / today across North, Central, South & Saurashtra Gujarat
        (d_2_ago, d_2_ago + timedelta(days=15), "GJ-CUST-009", "MAIN", [("GJ-MLK-CAN", Decimal("22"), Decimal("0")), ("GJ-DRP-16M", Decimal("44"), Decimal("0"))], "BANK_TRANSFER", "FULL", False, quo_ids[3]),  # leaves DRP-16M = 16 <= 20 -> Low stock!
        (d_2_ago, d_2_ago + timedelta(days=15), "GJ-CUST-005", "MAIN", [("GJ-INV-10K", Decimal("6"), Decimal("0")), ("GJ-ADH-20K", Decimal("60"), Decimal("0"))], "RTGS", "PARTIAL", False, None),
        (d_yest, d_yest + timedelta(days=15), "GJ-CUST-007", "RJT-MET", [("GJ-BRG-6205", Decimal("120"), Decimal("0"))], "UPI", "FULL", False, None),
        (d_yest, d_yest + timedelta(days=15), "GJ-CUST-010", "MAIN", [("GJ-UPV-110", Decimal("95"), Decimal("0")), ("GJ-VTR-800", Decimal("35"), Decimal("0"))], "CREDIT", "UNPAID", False, None),
        (today, today + timedelta(days=15), "GJ-CUST-022", "MAIN", [("GJ-CTN-60S", Decimal("180"), Decimal("0")), ("GJ-ADH-20K", Decimal("40"), Decimal("0"))], "CASH", "FULL", False, None),
        (today, today + timedelta(days=15), "GJ-CUST-025", "KUT-MUN", [("GJ-PMP-3HP", Decimal("8"), Decimal("0")), ("GJ-SLR-550", Decimal("12"), Decimal("0"))], "CREDIT", "UNPAID", False, None),
    ]

    posted_invoices: list[tuple] = []
    for idx, (inv_dt, due_dt, c_code, wh_code, items, pmeth, pay_mode, use_dc, qid) in enumerate(sales_flows, start=1):
        cust = customers[c_code]
        wh = warehouses[wh_code]
        trade_lines = [
            TradeLineItemInput(
                product_id=products[sku].id,
                quantity=qty,
                unit_price=products[sku].selling_price,
                discount_percent=disc,
                gst_rate=products[sku].gst_rate,
            )
            for sku, qty, disc in items
        ]

        so = create_sales_order(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=SalesOrderCreateRequest(
                order_date=inv_dt,
                delivery_date=inv_dt + timedelta(days=2),
                customer_id=cust.id,
                warehouse_id=wh.id,
                quotation_id=qid,
                notes=f"{GJ_MARKER} Order from {cust.city}",
                items=trade_lines,
            ),
        )
        confirm_sales_order(db, company_id=company_id, user_id=user_id, so_id=so.id)

        if use_dc:
            dc = create_delivery_challan(
                db,
                company_id=company_id,
                user_id=user_id,
                payload=DeliveryChallanCreateRequest(
                    challan_date=inv_dt,
                    sales_order_id=so.id,
                    notes=f"{GJ_MARKER} Roadway dispatch to {cust.city}",
                    items=[DeliveryChallanItemInput(sales_item_id=si.id, quantity=si.quantity) for si in so.items],
                ),
            )
            dc_cogs = db.scalar(
                select(func.coalesce(func.sum(InventoryTransaction.total_value), 0)).where(
                    InventoryTransaction.company_id == company_id,
                    InventoryTransaction.reference_type == "DELIVERY_CHALLAN",
                    InventoryTransaction.reference_id == dc.id,
                )
            )
            dc_cogs_dec = Decimal(str(dc_cogs or "0.00")).quantize(Decimal("0.01"))
            if dc_cogs_dec > 0:
                cogs_acc = get_account_by_code(db, company_id, "5000")
                inv_acc = get_account_by_code(db, company_id, "1200")
                post_balanced_journal_entry(
                    db,
                    company_id=company_id,
                    entry_date=inv_dt,
                    voucher_type="SALES",
                    narration=f"COGS for Delivery Challan {dc.challan_number}",
                    reference_type="DELIVERY_CHALLAN_COGS",
                    reference_id=dc.id,
                    created_by=user_id,
                    lines=[
                        {"account_id": cogs_acc.id, "debit": dc_cogs_dec, "credit": Decimal("0.00")},
                        {"account_id": inv_acc.id, "debit": Decimal("0.00"), "credit": dc_cogs_dec},
                    ],
                )
                db.commit()

        inv = create_sales_invoice(
            db,
            company_id=company_id,
            user_id=user_id,
            payload=SalesInvoiceCreateRequest(
                invoice_date=inv_dt,
                due_date=due_dt,
                customer_id=cust.id,
                warehouse_id=wh.id,
                sales_order_id=so.id,
                deduct_stock=not use_dc,
                payment_method=pmeth,
                notes=f"{GJ_MARKER} GST Invoice for {cust.city}, Gujarat",
                items=trade_lines,
            ),
        )
        posted_invoices.append((inv, cust.id, pay_mode, pmeth))

        if pay_mode == "FULL":
            record_customer_payment(
                db,
                company_id=company_id,
                user_id=user_id,
                payload=CustomerPaymentCreateRequest(
                    payment_date=min(today, inv_dt + timedelta(days=2)),
                    customer_id=cust.id,
                    invoice_id=inv.id,
                    payment_method=pmeth if pmeth != "CREDIT" else "BANK_TRANSFER",
                    reference_number=f"REC-GJ-{idx:03d}",
                    amount=inv.grand_total,
                    notes=f"{GJ_MARKER} Full customer receipt ({cust.city})",
                ),
            )
        elif pay_mode == "PARTIAL":
            part_amt = (inv.grand_total * Decimal("0.45")).quantize(Decimal("0.01"))
            record_customer_payment(
                db,
                company_id=company_id,
                user_id=user_id,
                payload=CustomerPaymentCreateRequest(
                    payment_date=min(today, inv_dt + timedelta(days=3)),
                    customer_id=cust.id,
                    invoice_id=inv.id,
                    payment_method="NEFT",
                    reference_number=f"REC-GJ-PT{idx:03d}",
                    amount=part_amt,
                    notes=f"{GJ_MARKER} Partial customer payment ({cust.city})",
                ),
            )

    # Active confirmed & draft Sales Orders awaiting billing across Gujarat districts
    pending_so = create_sales_order(
        db,
        company_id=company_id,
        user_id=user_id,
        payload=SalesOrderCreateRequest(
            order_date=today,
            delivery_date=today + timedelta(days=4),
            customer_id=customers["GJ-CUST-016"].id,
            warehouse_id=warehouses["VAP-GIDC"].id,
            notes=f"{GJ_MARKER} Valsad Hardware Order Confirmed (Ready for Dispatch)",
            items=[TradeLineItemInput(product_id=products["GJ-HDPE-50L"].id, quantity=Decimal("40"), unit_price=products["GJ-HDPE-50L"].selling_price)],
        ),
    )
    confirm_sales_order(db, company_id=company_id, user_id=user_id, so_id=pending_so.id)

    create_sales_order(
        db,
        company_id=company_id,
        user_id=user_id,
        payload=SalesOrderCreateRequest(
            order_date=today,
            delivery_date=today + timedelta(days=6),
            customer_id=customers["GJ-CUST-021"].id,
            warehouse_id=warehouses["MAIN"].id,
            notes=f"{GJ_MARKER} Patan Textile Draft Order",
            items=[TradeLineItemInput(product_id=products["GJ-DEN-12Z"].id, quantity=Decimal("100"), unit_price=products["GJ-DEN-12Z"].selling_price)],
        ),
    )

    # 1 Sales Return & Credit Note from Unpaid Mehsana invoice
    mehsana_inv = posted_invoices[12][0]
    create_sales_return(
        db,
        company_id=company_id,
        user_id=user_id,
        payload=SalesReturnCreateRequest(
            return_date=today,
            customer_id=customers["GJ-CUST-010"].id,
            warehouse_id=warehouses["MAIN"].id,
            invoice_id=mehsana_inv.id,
            reason=f"{GJ_MARKER} Damaged uPVC pipe joints returned from Mehsana site",
            items=[ReturnLineInput(product_id=products["GJ-UPV-110"].id, quantity=Decimal("5"), unit_price=products["GJ-UPV-110"].selling_price, gst_rate=Decimal("18.00"))],
        ),
    )

    # Trigger live operational notifications (Low stock, Overdue invoices, Pending approvals)
    scan_live_notifications(db, company_id=company_id)
    return True


def seed_gujarat_erp_data(db: Session, company_code: str = "APSOL") -> dict:
    """Seed comprehensive All-Gujarat master and transactional ERP records idempotently."""
    seed_initial_data(db)
    company = _ensure_gujarat_company(db, company_code)
    admin_user = db.scalar(select(User).order_by(User.id.asc()))
    user_id = admin_user.id if admin_user else 1

    warehouses = _ensure_warehouses(db, company.id)
    units, categories = _ensure_units_and_categories(db, company.id)
    customers = _ensure_customers(db, company.id, user_id)
    suppliers = _ensure_suppliers(db, company.id, user_id)
    products = _ensure_products(db, company.id, categories, units, warehouses)

    tx_created = _seed_gujarat_transactions(
        db,
        company_id=company.id,
        user_id=user_id,
        customers=customers,
        suppliers=suppliers,
        products=products,
        warehouses=warehouses,
    )

    return {
        "company_id": company.id,
        "company_code": company.code,
        "company_state": company.state,
        "warehouses": len(warehouses),
        "categories": len(categories),
        "customers": len(customers),
        "suppliers": len(suppliers),
        "products": len(products),
        "transactions_seeded_now": tx_created,
    }


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Seed All-Gujarat ERP dataset for ERP.APsolutions.")
    parser.add_argument("--company-code", default="APSOL", help="Target company code (default: APSOL)")
    args = parser.parse_args(argv)

    with SessionLocal() as session:
        summary = seed_gujarat_erp_data(session, company_code=args.company_code)
        print("All-Gujarat ERP seed completed:", summary)


if __name__ == "__main__":
    main()
