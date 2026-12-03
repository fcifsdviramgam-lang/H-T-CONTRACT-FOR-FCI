import os
import hashlib
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import Role, Permission, User, HandlingActivityType, AppSetting
from app.security import hash_password

DEFAULT_ROLES = [
    ("ADMIN", "Administrator", "Full administrative, rate, workslip, billing, user, and audit control"),
    ("FIELD_USER", "Field User", "Field operations at depots, railway goods sheds, and godowns"),
]

DEFAULT_PERMISSIONS = [
    ("dashboard", "Dashboard", "View operational dashboard"),
    ("receipt", "Receipt Operation", "Manage receipt operations, rakes, wagons, and receipt activities"),
    ("issue", "Issue Operation", "Manage issue operations, gang allocations, and dispatches"),
    ("labour", "Labour Management", "Manage labourers, gangs, attendance, and productivity"),
    ("truck", "Truck Management", "Manage trucks, trips, and truck-wagon reconciliation"),
    ("workslip", "Workslip Management", "Generate, verify, approve, and print workslips"),
    ("bill", "Bill Management", "Generate, verify, approve, and track contractor bills"),
    ("contract", "Contract & Rate Settings", "Configure contracts, rate schedules, and taxes"),
    ("user", "User Management", "Create and manage user accounts and permissions"),
    ("report", "Reports & MIS", "View and export operational, labour, and financial MIS reports"),
    ("audit", "Audit Trail", "View immutable audit logs"),
    ("settings", "Application Settings", "Manage master data and application configuration"),
]

DEFAULT_ACTIVITY_TYPES = [
    ("WAGON_UNLOADING", "Wagon Unloading", "वैगन अनलोडिंग", "RECEIPT", False, []),
    ("DIRECT_WAGON_TO_TRUCK", "Direct Wagon-to-Truck Loading", "सीधा वैगन से ट्रक लोडिंग", "RECEIPT", True, ["WAGON_UNLOADING", "PLATFORM_TO_TRUCK"]),
    ("WAGON_TO_PLATFORM_PILLING", "Wagon-to-Platform Pilling", "वैगन से प्लेटफॉर्म पाइलिंग", "RECEIPT", True, ["WAGON_UNLOADING", "PILLING"]),
    ("PILLING", "Pilling", "पाइलिंग", "BOTH", False, []),
    ("DE_PILLING", "De-pilling", "डी-पाइलिंग", "BOTH", False, []),
    ("PLATFORM_TO_TRUCK", "Platform-to-Truck Loading", "प्लेटफॉर्म से ट्रक लोडिंग", "RECEIPT", False, []),
    ("TRUCK_UNLOADING_DEPOT", "Truck Unloading at Depot", "डिपो पर ट्रक अनलोडिंग", "RECEIPT", False, []),
    ("STACKING_GODOWN", "Stacking Inside Godown", "गोदाम में स्टैकिंग", "BOTH", False, []),
    ("RESTACKING", "Restacking", "री-स्टैकिंग", "BOTH", False, []),
    ("DESTACKING", "Destacking", "डी-स्टैकिंग", "ISSUE", False, []),
    ("GODOWN_TO_TRUCK_LOADING", "Loading from Godown into Truck", "गोदाम से ट्रक लोडिंग", "ISSUE", False, []),
    ("TRUCK_UNLOADING_SIDING", "Truck Unloading at Railway Siding", "रेलवे साइडिंग पर ट्रक अनलोडिंग", "ISSUE", False, []),
    ("DIRECT_TRUCK_TO_WAGON", "Direct Truck-to-Wagon Loading", "सीधा ट्रक से वैगन लोडिंग", "ISSUE", True, ["TRUCK_UNLOADING_SIDING", "WAGON_LOADING"]),
    ("PLATFORM_TO_WAGON", "Platform-to-Wagon Loading", "प्लेटफॉर्म से वैगन लोडिंग", "ISSUE", False, []),
    ("WAGON_LOADING", "Wagon Loading", "वैगन लोडिंग", "ISSUE", False, []),
    ("WAFERY", "Wafery Operations", "वेफरी कार्य", "BOTH", False, []),
    ("TRANSPORTATION", "Road Transportation", "सड़क परिवहन", "BOTH", False, []),
    ("OTHER_AUTHORIZED", "Other Contract-Authorized Activity", "अन्य अनुबंधित कार्य", "BOTH", False, []),
]


def bootstrap_system(db: Session) -> None:
    """Idempotently seeds roles, permissions, configurable activity types, and initial Admin (if configured)."""
    for code, name, desc in DEFAULT_ROLES:
        if not db.query(Role).filter(Role.code == code).first():
            db.add(Role(code=code, name=name, description=desc))
    db.flush()

    for code, mod, desc in DEFAULT_PERMISSIONS:
        if not db.query(Permission).filter(Permission.code == code).first():
            db.add(Permission(code=code, module_name=mod, description=desc))

    for code, name, name_hi, cat, is_comp, excludes in DEFAULT_ACTIVITY_TYPES:
        if not db.query(HandlingActivityType).filter(HandlingActivityType.code == code).first():
            db.add(
                HandlingActivityType(
                    code=code,
                    name=name,
                    name_hi=name_hi,
                    category=cat,
                    is_composite=is_comp,
                    excludes_activity_codes=excludes,
                    default_billable=False,
                )
            )

    default_settings = [
        ("organization_name", "Food Corporation of India (FCI)", "Header organization name for printouts"),
        ("workslip_header_title", "HANDLING & TRANSPORT WORKSLIP", "Printable workslip title"),
        ("bill_header_title", "CONTRACTOR H&T BILL", "Printable bill title"),
        ("default_bag_weight_kg", "50", "Default standard bag weight in kg when weighment is not captured"),
    ]
    for key, val, desc in default_settings:
        if not db.query(AppSetting).filter(AppSetting.key == key).first():
            db.add(AppSetting(key=key, value=val, description=desc))

    settings = get_settings()
    admin_role = db.query(Role).filter(Role.code == "ADMIN").first()
    if admin_role and settings.DEFAULT_ADMIN_PASSWORD:
        existing_admin = db.query(User).filter(User.username == settings.DEFAULT_ADMIN_USERNAME).first()
        if not existing_admin:
            db.add(
                User(
                    username=settings.DEFAULT_ADMIN_USERNAME,
                    full_name=settings.DEFAULT_ADMIN_NAME,
                    email=settings.DEFAULT_ADMIN_EMAIL,
                    password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                    role_id=admin_role.id,
                    status="ACTIVE",
                    must_change_password=False,
                    module_permissions=[p[0] for p in DEFAULT_PERMISSIONS],
                )
            )
    # Owner-controlled, one-time recovery via private Render environment.
    recovery = os.getenv("ADMIN_RECOVERY_PASSWORD", "")
    if recovery:
        if len(recovery) < 16 or len(recovery.encode("utf-8")) > 72:
            raise ValueError("ADMIN_RECOVERY_PASSWORD must be 16–72 UTF-8 bytes")
        target = db.query(User).filter(User.username == settings.DEFAULT_ADMIN_USERNAME).first()
        if target and admin_role and target.role_id == admin_role.id and target.status == "ACTIVE":
            marker_key = "admin_recovery_consumed"
            marker = db.query(AppSetting).filter(AppSetting.key == marker_key).first()
            digest = hashlib.sha256(recovery.encode("utf-8")).hexdigest()
            if not marker or marker.value != digest:
                target.password_hash = hash_password(recovery)
                target.must_change_password = True
                if marker:
                    marker.value = digest
                else:
                    db.add(AppSetting(key=marker_key, value=digest, description="Consumed administrator recovery credential fingerprint"))
    db.commit()
