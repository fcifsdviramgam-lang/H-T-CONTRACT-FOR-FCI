from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    Date,
    DateTime,
    Numeric,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    Index,
    JSON,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow() -> datetime:
    return datetime.utcnow()


# ---------------------------------------------------------------------------
# 1. AUTHENTICATION, ROLES, PERMISSIONS & LOCATION SCOPING
# ---------------------------------------------------------------------------

class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False)  # ADMIN, FIELD_USER
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    users = relationship("User", back_populates="role")


class Permission(Base):
    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(80), unique=True, nullable=False)
    module_name = Column(String(80), nullable=False)
    description = Column(Text, nullable=True)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(150), unique=True, nullable=True)
    phone = Column(String(20), nullable=True)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    status = Column(String(20), nullable=False, default="ACTIVE")  # ACTIVE, INACTIVE, SUSPENDED
    must_change_password = Column(Boolean, default=False, nullable=False)
    session_version = Column(Integer, default=1, server_default='1', nullable=False)
    module_permissions = Column(JSON, default=list, nullable=False)  # e.g. ["receipt", "issue", "labour", "truck"]
    preferred_language = Column(String(10), default="en", nullable=False)
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    role = relationship("Role", back_populates="users")
    locations = relationship("UserLocation", back_populates="user", cascade="all, delete-orphan")


class UserLocation(Base):
    __tablename__ = "user_locations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    depot_id = Column(Integer, ForeignKey("depots.id", ondelete="CASCADE"), nullable=True)
    railway_siding_id = Column(Integer, ForeignKey("railway_sidings.id", ondelete="CASCADE"), nullable=True)
    location_label = Column(String(150), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    user = relationship("User", back_populates="locations")
    depot = relationship("Depot")
    railway_siding = relationship("RailwaySiding")


# ---------------------------------------------------------------------------
# 2. MASTER DATA: DEPOTS, SIDINGS, GODOWNS, COMMODITIES, CONTRACTORS
# ---------------------------------------------------------------------------

class Depot(Base):
    __tablename__ = "depots"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False)
    name = Column(String(150), nullable=False)
    district = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    address = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class RailwaySiding(Base):
    __tablename__ = "railway_sidings"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False)
    name = Column(String(150), nullable=False)
    station_name = Column(String(150), nullable=False)
    depot_id = Column(Integer, ForeignKey("depots.id"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    depot = relationship("Depot")


class Godown(Base):
    __tablename__ = "godowns"

    id = Column(Integer, primary_key=True, index=True)
    depot_id = Column(Integer, ForeignKey("depots.id"), nullable=False, index=True)
    godown_number = Column(String(40), nullable=False)
    capacity_mt = Column(Numeric(14, 3), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    __table_args__ = (UniqueConstraint("depot_id", "godown_number", name="uq_depot_godown_number"),)
    depot = relationship("Depot")


class Commodity(Base):
    __tablename__ = "commodities"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    default_bag_weight_kg = Column(Numeric(10, 3), default=Decimal("50.000"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class Contractor(Base):
    __tablename__ = "contractors"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    gstin = Column(String(20), nullable=True)
    pan = Column(String(20), nullable=True)
    contact_person = Column(String(120), nullable=True)
    contact_phone = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 3. CONTRACTS & CONFIGURABLE RATE SCHEDULES
# ---------------------------------------------------------------------------

class Contract(Base):
    __tablename__ = "contracts"

    id = Column(Integer, primary_key=True, index=True)
    contract_number = Column(String(80), unique=True, nullable=False, index=True)
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    contract_type = Column(String(80), nullable=False)  # HTC, Handling Only, Transport Only, Railhead HTC
    depot_id = Column(Integer, ForeignKey("depots.id"), nullable=True)
    railway_siding_id = Column(Integer, ForeignKey("railway_sidings.id"), nullable=True)
    commencement_date = Column(Date, nullable=False)
    expiry_date = Column(Date, nullable=False)
    tender_reference = Column(String(120), nullable=True)
    work_order_reference = Column(String(120), nullable=True)
    sor_percentage_modifier = Column(Numeric(8, 4), default=Decimal("0.0000"), nullable=False)  # e.g. +12.5 or -5.0
    default_gst_percent = Column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    default_tds_percent = Column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    rounding_rule = Column(String(30), default="NEAREST_PAISA", nullable=False)  # NEAREST_PAISA, NEAREST_RUPEE, FLOOR_RUPEE
    authorized_deductions_config = Column(JSON, default=list, nullable=False)
    amendments_notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    contractor = relationship("Contractor")
    depot = relationship("Depot")
    railway_siding = relationship("RailwaySiding")
    rates = relationship("ContractRate", back_populates="contract", cascade="all, delete-orphan")


class HandlingActivityType(Base):
    __tablename__ = "handling_activity_types"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(60), unique=True, nullable=False)
    name = Column(String(150), nullable=False)
    name_hi = Column(String(150), nullable=True)
    category = Column(String(30), nullable=False, default="BOTH")  # RECEIPT, ISSUE, BOTH
    is_composite = Column(Boolean, default=False, nullable=False)
    excludes_activity_codes = Column(JSON, default=list, nullable=False)  # Prevents double billing composite + sub-activities
    default_billable = Column(Boolean, default=False, nullable=False)  # Must be explicitly permitted by contract
    is_active = Column(Boolean, default=True, nullable=False)


class ContractRate(Base):
    __tablename__ = "contract_rates"

    id = Column(Integer, primary_key=True, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_type_id = Column(Integer, ForeignKey("handling_activity_types.id"), nullable=False, index=True)
    schedule_item_number = Column(String(50), nullable=False)
    description = Column(Text, nullable=False)
    unit_of_measurement = Column(String(40), nullable=False)
    # Supported units: PER_BAG, PER_100_BAGS, PER_1000_BAGS, PER_QUINTAL, PER_MT, PER_TRUCK, PER_TRIP, PER_MT_KM, PER_WAGON, CUSTOM
    rate_mode = Column(String(20), nullable=False, default="FIXED")  # FIXED, SOR_PERCENT
    base_rate = Column(Numeric(14, 4), nullable=False)
    sor_percent_adjustment = Column(Numeric(8, 4), default=Decimal("0.0000"), nullable=False)
    effective_rate = Column(Numeric(14, 4), nullable=False)
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date, nullable=True)
    is_billable = Column(Boolean, default=True, nullable=False)
    allow_with_composite = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    contract = relationship("Contract", back_populates="rates")
    activity_type = relationship("HandlingActivityType")


class ContractRateRevision(Base):
    __tablename__ = "contract_rate_revisions"

    id = Column(Integer, primary_key=True, index=True)
    contract_rate_id = Column(Integer, ForeignKey("contract_rates.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_rate = Column(Numeric(14, 4), nullable=False)
    new_rate = Column(Numeric(14, 4), nullable=False)
    effective_from = Column(Date, nullable=False)
    reason = Column(Text, nullable=False)
    revised_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    revised_at = Column(DateTime, default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 4. OPERATIONS (RECEIPT & ISSUE), RAILWAY RAKES & WAGONS
# ---------------------------------------------------------------------------

class Operation(Base):
    __tablename__ = "operations"

    id = Column(Integer, primary_key=True, index=True)
    operation_number = Column(String(60), unique=True, nullable=False, index=True)
    operation_kind = Column(String(20), nullable=False, index=True)  # RECEIPT, ISSUE
    operation_subtype = Column(String(50), nullable=False)
    # RECEIPT: RAILWAY_RECEIPT, ROAD_RECEIPT, DEPOT_TO_DEPOT_RECEIPT, OTHER_AUTHORIZED_RECEIPT
    # ISSUE: RAILWAY_DISPATCH, ROAD_DISPATCH, DEPOT_TO_DEPOT_TRANSFER, OTHER_AUTHORIZED_ISSUE
    operation_date = Column(Date, nullable=False, index=True)
    expiry_date = Column(Date, nullable=True)
    depot_id = Column(Integer, ForeignKey("depots.id"), nullable=False, index=True)
    railway_siding_id = Column(Integer, ForeignKey("railway_sidings.id"), nullable=True)
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id"), nullable=False, index=True)
    commodity_id = Column(Integer, ForeignKey("commodities.id"), nullable=False)
    variety = Column(String(80), nullable=True)
    crop_year = Column(String(20), nullable=True)
    consignor = Column(String(150), nullable=True)
    consignee = Column(String(150), nullable=True)
    destination = Column(String(150), nullable=True)
    railway_receipt_number = Column(String(80), nullable=True)
    movement_order_number = Column(String(80), nullable=True)
    release_order_number = Column(String(80), nullable=True)
    planned_wagons = Column(Integer, default=0, nullable=False)
    planned_trucks = Column(Integer, default=0, nullable=False)
    expected_bags = Column(Integer, default=0, nullable=False)
    expected_weight_mt = Column(Numeric(15, 5), default=Decimal("0.00000"), nullable=False)
    actual_physical_bags = Column(Integer, default=0, nullable=False)
    actual_physical_weight_mt = Column(Numeric(14, 4), default=Decimal("0.0000"), nullable=False)
    status = Column(String(30), default="IN_PROGRESS", nullable=False, index=True)
    # DRAFT, IN_PROGRESS, SUBMITTED, RETURNED, VERIFIED, APPROVED, LOCKED
    is_locked = Column(Boolean, default=False, nullable=False)
    remarks = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    verified_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    version = Column(Integer, default=1, nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("expected_bags >= 0", name="ck_op_expected_bags_nonneg"),
        CheckConstraint("actual_physical_bags >= 0", name="ck_op_actual_bags_nonneg"),
    )

    depot = relationship("Depot")
    railway_siding = relationship("RailwaySiding")
    contractor = relationship("Contractor")
    contract = relationship("Contract")
    commodity = relationship("Commodity")
    created_by = relationship("User", foreign_keys=[created_by_id])
    rakes = relationship("RailwayRake", back_populates="operation", cascade="all, delete-orphan")
    wagons = relationship("RailwayWagon", back_populates="operation", cascade="all, delete-orphan")


class RailwayRake(Base):
    __tablename__ = "railway_rakes"

    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    rake_number = Column(String(80), nullable=False, index=True)
    railway_station = Column(String(150), nullable=True)
    railway_receipt_number = Column(String(80), nullable=True)
    placement_datetime = Column(DateTime, nullable=True)
    release_datetime = Column(DateTime, nullable=True)
    total_wagons = Column(Integer, default=0, nullable=False)
    status = Column(String(30), default="ACTIVE", nullable=False)  # ACTIVE, COMPLETED, CANCELLED
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    operation = relationship("Operation", back_populates="rakes")
    wagons = relationship("RailwayWagon", back_populates="rake")


class RailwayWagon(Base):
    __tablename__ = "railway_wagons"

    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    rake_id = Column(Integer, ForeignKey("railway_rakes.id", ondelete="SET NULL"), nullable=True, index=True)
    wagon_number = Column(String(40), nullable=False, index=True)
    wagon_type = Column(String(40), nullable=True)  # BCN, BCNHL, BCNA, etc.
    commodity_id = Column(Integer, ForeignKey("commodities.id"), nullable=False)
    expected_bags = Column(Integer, default=0, nullable=False)
    expected_weight_mt = Column(Numeric(15, 5), default=Decimal("0.00000"), nullable=False)
    actual_bags = Column(Integer, default=0, nullable=False)
    actual_weight_mt = Column(Numeric(14, 4), default=Decimal("0.0000"), nullable=False)
    damaged_bags = Column(Integer, default=0, nullable=False)
    shortage_bags = Column(Integer, default=0, nullable=False)
    excess_bags = Column(Integer, default=0, nullable=False)
    balance_bags = Column(Integer, default=0, nullable=False)
    start_time = Column(DateTime, nullable=True)
    completion_time = Column(DateTime, nullable=True)
    status = Column(String(40), default="PENDING", nullable=False, index=True)
    # PENDING, GANG_ALLOCATED, UNLOADING_IN_PROGRESS, LOADING_IN_PROGRESS, PARTIALLY_UNLOADED, PARTIALLY_LOADED, UNLOADING_COMPLETED, LOADING_COMPLETED, VERIFIED
    remarks = Column(Text, nullable=True)
    version = Column(Integer, default=1, nullable=False)  # Optimistic locking for concurrent field users
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("operation_id", "wagon_number", name="uq_operation_wagon_number"),
        CheckConstraint("expected_bags >= 0", name="ck_wagon_expected_nonneg"),
        CheckConstraint("actual_bags >= 0", name="ck_wagon_actual_nonneg"),
        CheckConstraint("damaged_bags >= 0", name="ck_wagon_damaged_nonneg"),
    )

    operation = relationship("Operation", back_populates="wagons")
    rake = relationship("RailwayRake", back_populates="wagons")
    commodity = relationship("Commodity")


# ---------------------------------------------------------------------------
# 5. LABOUR & GANG MANAGEMENT
# ---------------------------------------------------------------------------

class Labourer(Base):
    __tablename__ = "labourers"

    id = Column(Integer, primary_key=True, index=True)
    labour_code = Column(String(40), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    mobile_number = Column(String(20), nullable=True)
    category = Column(String(50), nullable=False, default="HANDLING_LABOUR")  # SARDAR, MANDAL, HANDLING_LABOUR, STITCHER, WEIGHER
    joining_date = Column(Date, nullable=True)
    current_gang_id = Column(Integer, ForeignKey("labour_gangs.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    contractor = relationship("Contractor")


class LabourGang(Base):
    __tablename__ = "labour_gangs"

    id = Column(Integer, primary_key=True, index=True)
    gang_code = Column(String(40), unique=True, nullable=False, index=True)
    gang_name = Column(String(120), nullable=False)
    gang_leader_name = Column(String(150), nullable=True)
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    assigned_depot_id = Column(Integer, ForeignKey("depots.id"), nullable=True)
    assigned_siding_id = Column(Integer, ForeignKey("railway_sidings.id"), nullable=True)
    total_labour_count = Column(Integer, default=0, nullable=False)
    availability_status = Column(String(30), default="AVAILABLE", nullable=False)  # AVAILABLE, ENGAGED, SPLIT, INACTIVE
    allow_subgroup_split = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    contractor = relationship("Contractor")


class GangMember(Base):
    __tablename__ = "gang_members"

    id = Column(Integer, primary_key=True, index=True)
    gang_id = Column(Integer, ForeignKey("labour_gangs.id", ondelete="CASCADE"), nullable=False, index=True)
    labourer_id = Column(Integer, ForeignKey("labourers.id", ondelete="CASCADE"), nullable=False, index=True)
    effective_from = Column(DateTime, default=utcnow, nullable=False)
    effective_to = Column(DateTime, nullable=True)  # NULL = current active member; populated = historical record
    is_temporary_transfer = Column(Boolean, default=False, nullable=False)
    remarks = Column(Text, nullable=True)


class LabourAttendance(Base):
    __tablename__ = "labour_attendance"

    id = Column(Integer, primary_key=True, index=True)
    attendance_date = Column(Date, nullable=False, index=True)
    shift = Column(String(20), nullable=False, default="DAY")  # DAY, NIGHT, GENERAL
    labourer_id = Column(Integer, ForeignKey("labourers.id", ondelete="CASCADE"), nullable=False, index=True)
    gang_id = Column(Integer, ForeignKey("labour_gangs.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), nullable=False)  # PRESENT, ABSENT, HALF_DAY
    in_time = Column(DateTime, nullable=True)
    out_time = Column(DateTime, nullable=True)
    overtime_hours = Column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    remarks = Column(Text, nullable=True)
    marked_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("attendance_date", "shift", "labourer_id", name="uq_attendance_day_shift_labour"),
    )


# ---------------------------------------------------------------------------
# 6. TRUCK & TRIP MANAGEMENT
# ---------------------------------------------------------------------------

class Truck(Base):
    __tablename__ = "trucks"

    id = Column(Integer, primary_key=True, index=True)
    registration_number = Column(String(30), unique=True, nullable=False, index=True)
    truck_type = Column(String(50), nullable=True)  # 6-Wheeler, 10-Wheeler, 12-Wheeler, Tractor-Trolley
    capacity_mt = Column(Numeric(10, 3), nullable=True)
    capacity_bags = Column(Integer, nullable=True)
    owner_transporter = Column(String(150), nullable=True)
    driver_name = Column(String(120), nullable=True)
    driver_contact = Column(String(20), nullable=True)
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    status = Column(String(30), default="AVAILABLE", nullable=False, index=True)
    # AVAILABLE, ASSIGNED, WAITING_FOR_LOADING, LOADING_IN_PROGRESS, LOADED, IN_TRANSIT, WAITING_FOR_UNLOADING, UNLOADING_IN_PROGRESS, UNLOADED, TRIP_COMPLETED, UNAVAILABLE
    document_validity_notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    contractor = relationship("Contractor")


class TruckTrip(Base):
    __tablename__ = "truck_trips"

    id = Column(Integer, primary_key=True, index=True)
    trip_number = Column(String(60), unique=True, nullable=False, index=True)
    trip_date = Column(Date, nullable=False, index=True)
    truck_id = Column(Integer, ForeignKey("trucks.id"), nullable=False, index=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    wagon_id = Column(Integer, ForeignKey("railway_wagons.id", ondelete="SET NULL"), nullable=True, index=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True)
    commodity_id = Column(Integer, ForeignKey("commodities.id"), nullable=False)
    source_location = Column(String(150), nullable=False)
    destination_location = Column(String(150), nullable=False)
    bags_loaded = Column(Integer, default=0, nullable=False)
    bags_unloaded = Column(Integer, default=0, nullable=False)
    balance_bags = Column(Integer, default=0, nullable=False)
    gross_weight_mt = Column(Numeric(14, 4), nullable=True)
    tare_weight_mt = Column(Numeric(14, 4), nullable=True)
    net_weight_mt = Column(Numeric(14, 4), nullable=True)
    loading_gang_id = Column(Integer, ForeignKey("labour_gangs.id", ondelete="SET NULL"), nullable=True)
    unloading_gang_id = Column(Integer, ForeignKey("labour_gangs.id", ondelete="SET NULL"), nullable=True)
    arrival_time = Column(DateTime, nullable=True)
    loading_start_time = Column(DateTime, nullable=True)
    loading_completion_time = Column(DateTime, nullable=True)
    departure_time = Column(DateTime, nullable=True)
    destination_arrival_time = Column(DateTime, nullable=True)
    unloading_completion_time = Column(DateTime, nullable=True)
    trip_distance_km = Column(Numeric(10, 3), nullable=True)
    status = Column(String(30), default="ASSIGNED", nullable=False, index=True)
    discrepancy_notes = Column(Text, nullable=True)
    remarks = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("bags_loaded >= 0", name="ck_trip_loaded_nonneg"),
        CheckConstraint("bags_unloaded >= 0", name="ck_trip_unloaded_nonneg"),
    )

    truck = relationship("Truck")
    operation = relationship("Operation")
    wagon = relationship("RailwayWagon")


# ---------------------------------------------------------------------------
# 7. GANG ALLOCATION, UNIVERSAL HANDLING TRANSACTIONS & PHYSICAL MOVEMENTS
# ---------------------------------------------------------------------------

class GangAssignment(Base):
    __tablename__ = "gang_assignments"

    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    gang_id = Column(Integer, ForeignKey("labour_gangs.id"), nullable=False, index=True)
    subgroup_label = Column(String(40), nullable=True)  # Allows explicit gang split into subgroups
    wagon_id = Column(Integer, ForeignKey("railway_wagons.id", ondelete="SET NULL"), nullable=True, index=True)
    truck_id = Column(Integer, ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True, index=True)
    truck_trip_id = Column(Integer, ForeignKey("truck_trips.id", ondelete="SET NULL"), nullable=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True)
    activity_type_id = Column(Integer, ForeignKey("handling_activity_types.id"), nullable=False)
    labour_count = Column(Integer, default=0, nullable=False)
    planned_bags = Column(Integer, default=0, nullable=False)
    actual_bags = Column(Integer, default=0, nullable=False)
    start_time = Column(DateTime, nullable=True)
    completion_time = Column(DateTime, nullable=True)
    status = Column(String(30), default="ASSIGNED", nullable=False)  # ASSIGNED, IN_PROGRESS, COMPLETED, CANCELLED
    remarks = Column(Text, nullable=True)
    assigned_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class PhysicalMovement(Base):
    """Tracks actual physical stock received/issued separately from multi-stage handling activity volume."""
    __tablename__ = "physical_movements"

    id = Column(Integer, primary_key=True, index=True)
    handling_transaction_id = Column(Integer, ForeignKey('handling_transactions.id'), unique=True, nullable=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    movement_kind = Column(String(20), nullable=False)  # RECEIPT, ISSUE
    movement_date = Column(Date, nullable=False, index=True)
    commodity_id = Column(Integer, ForeignKey("commodities.id"), nullable=False)
    wagon_id = Column(Integer, ForeignKey("railway_wagons.id", ondelete="SET NULL"), nullable=True, index=True)
    truck_trip_id = Column(Integer, ForeignKey("truck_trips.id", ondelete="SET NULL"), nullable=True, index=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True)
    stack_number = Column(String(40), nullable=True)
    physical_bags = Column(Integer, nullable=False)
    physical_weight_mt = Column(Numeric(14, 4), default=Decimal("0.0000"), nullable=False)
    damaged_bags = Column(Integer, default=0, nullable=False)
    shortage_bags = Column(Integer, default=0, nullable=False)
    excess_bags = Column(Integer, default=0, nullable=False)
    remarks = Column(Text, nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("physical_bags >= 0", name="ck_phys_bags_nonneg"),
    )


class BagTransfer(Base):
    """One immutable, wagon-scoped transfer linked to one handling entry."""
    __tablename__ = "bag_transfers"

    id = Column(Integer, primary_key=True)
    handling_transaction_id = Column(Integer, ForeignKey("handling_transactions.id"), nullable=False, unique=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    wagon_id = Column(Integer, ForeignKey("railway_wagons.id"), nullable=False, index=True)
    commodity_id = Column(Integer, ForeignKey("commodities.id"), nullable=False)
    source = Column(String(20), nullable=False)
    destination = Column(String(20), nullable=False)
    truck_id = Column(Integer, ForeignKey("trucks.id"), nullable=True)
    bags = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    __table_args__ = (CheckConstraint("bags > 0", name="ck_bag_transfer_positive"),)


class HandlingTransaction(Base):
    """Universal Handling Activity Entry across Receipt & Issue operations."""
    __tablename__ = "handling_transactions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_code = Column(String(60), unique=True, nullable=False, index=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    operation_kind = Column(String(20), nullable=False, index=True)  # RECEIPT, ISSUE
    transaction_date = Column(Date, nullable=False, index=True)
    shift = Column(String(20), default="DAY", nullable=False)
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    depot_id = Column(Integer, ForeignKey("depots.id"), nullable=False, index=True)
    railway_siding_id = Column(Integer, ForeignKey("railway_sidings.id"), nullable=True)
    commodity_id = Column(Integer, ForeignKey("commodities.id"), nullable=False)
    source_location = Column(String(150), nullable=False)
    destination_location = Column(String(150), nullable=False)
    wagon_id = Column(Integer, ForeignKey("railway_wagons.id", ondelete="SET NULL"), nullable=True, index=True)
    truck_id = Column(Integer, ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True, index=True)
    truck_trip_id = Column(Integer, ForeignKey("truck_trips.id", ondelete="SET NULL"), nullable=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True)
    stack_number = Column(String(40), nullable=True)
    gang_id = Column(Integer, ForeignKey("labour_gangs.id", ondelete="SET NULL"), nullable=True, index=True)
    labour_count = Column(Integer, default=0, nullable=False)
    activity_type_id = Column(Integer, ForeignKey("handling_activity_types.id"), nullable=False, index=True)
    planned_bags = Column(Integer, default=0, nullable=False)
    actual_bags = Column(Integer, nullable=False)
    weight_mt = Column(Numeric(14, 4), default=Decimal("0.0000"), nullable=False)
    distance_km = Column(Numeric(10, 3), nullable=True)
    start_time = Column(DateTime, nullable=True)
    end_time = Column(DateTime, nullable=True)
    is_physical_stock_event = Column(Boolean, default=False, nullable=False)
    remarks = Column(Text, nullable=True)
    entered_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    verified_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    approval_status = Column(String(30), default="PENDING", nullable=False, index=True)
    # DRAFT, PENDING, SUBMITTED, RETURNED, VERIFIED, APPROVED, CANCELLED
    is_locked = Column(Boolean, default=False, nullable=False)
    return_reason = Column(Text, nullable=True)
    version = Column(Integer, default=1, nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("planned_bags >= 0", name="ck_ht_planned_bags_nonneg"),
        CheckConstraint("actual_bags >= 0", name="ck_ht_actual_bags_nonneg"),
        CheckConstraint("labour_count >= 0", name="ck_ht_labour_count_nonneg"),
    )

    operation = relationship("Operation")
    activity_type = relationship("HandlingActivityType")
    wagon = relationship("RailwayWagon")
    truck = relationship("Truck")
    gang = relationship("LabourGang")
    revisions = relationship("HandlingTransactionRevision", back_populates="transaction", cascade="all, delete-orphan")


class HandlingTransactionRevision(Base):
    """Preserves original record values when an Administrator authorizes a correction on an approved entry."""
    __tablename__ = "handling_transaction_revisions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(Integer, ForeignKey("handling_transactions.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number = Column(Integer, nullable=False)
    previous_snapshot = Column(JSON, nullable=False)
    updated_snapshot = Column(JSON, nullable=False)
    reason = Column(Text, nullable=False)
    authorized_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    authorized_at = Column(DateTime, default=utcnow, nullable=False)

    transaction = relationship("HandlingTransaction", back_populates="revisions")


class OperationApproval(Base):
    __tablename__ = "operation_approvals"

    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(Integer, ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(30), nullable=False)  # SUBMITTED, VERIFIED, APPROVED, RETURNED, LOCKED, REOPENED
    acted_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    remarks = Column(Text, nullable=True)
    acted_at = Column(DateTime, default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 8. WORKSLIP MANAGEMENT (WITH DUPLICATE PREVENTION & PARTIAL INCLUSION)
# ---------------------------------------------------------------------------

class Workslip(Base):
    __tablename__ = "workslips"

    id = Column(Integer, primary_key=True, index=True)
    workslip_number = Column(String(60), unique=True, nullable=False, index=True)
    workslip_date = Column(Date, nullable=False, index=True)
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id"), nullable=False, index=True)
    depot_id = Column(Integer, ForeignKey("depots.id"), nullable=False, index=True)
    railway_siding_id = Column(Integer, ForeignKey("railway_sidings.id"), nullable=True)
    operation_id = Column(Integer, ForeignKey("operations.id"), nullable=True, index=True)
    operation_kind = Column(String(20), nullable=False)  # RECEIPT, ISSUE, COMBINED
    rake_number = Column(String(80), nullable=True)
    railway_receipt_number = Column(String(80), nullable=True)
    commodity_id = Column(Integer, ForeignKey("commodities.id"), nullable=True)
    period_from = Column(Date, nullable=True)
    period_to = Column(Date, nullable=True)
    total_bags = Column(Integer, default=0, nullable=False)
    total_weight_mt = Column(Numeric(14, 4), default=Decimal("0.0000"), nullable=False)
    total_amount = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    status = Column(String(30), default="DRAFT", nullable=False, index=True)
    # DRAFT, SUBMITTED, UNDER_VERIFICATION, RETURNED, VERIFIED, APPROVED, INCLUDED_IN_BILL, CANCELLED
    is_locked = Column(Boolean, default=False, nullable=False)
    remarks = Column(Text, nullable=True)
    revision_notes = Column(Text, nullable=True)
    prepared_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    verified_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    version = Column(Integer, default=1, nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    contractor = relationship("Contractor")
    contract = relationship("Contract")
    depot = relationship("Depot")
    items = relationship("WorkslipItem", back_populates="workslip", cascade="all, delete-orphan")


class WorkslipItem(Base):
    __tablename__ = "workslip_items"

    id = Column(Integer, primary_key=True, index=True)
    workslip_id = Column(Integer, ForeignKey("workslips.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_type_id = Column(Integer, ForeignKey("handling_activity_types.id"), nullable=False)
    contract_rate_id = Column(Integer, ForeignKey("contract_rates.id"), nullable=True)
    schedule_item_number = Column(String(50), nullable=True)
    description = Column(Text, nullable=False)
    unit_of_measurement = Column(String(40), nullable=False)
    quantity = Column(Numeric(14, 4), nullable=False)
    bags_count = Column(Integer, default=0, nullable=False)
    weight_mt = Column(Numeric(14, 4), default=Decimal("0.0000"), nullable=False)
    distance_km = Column(Numeric(10, 3), nullable=True)
    applicable_rate = Column(Numeric(14, 4), nullable=False)
    calculated_amount = Column(Numeric(16, 2), nullable=False)
    wagon_summary = Column(Text, nullable=True)
    truck_summary = Column(Text, nullable=True)

    workslip = relationship("Workslip", back_populates="items")
    activity_type = relationship("HandlingActivityType")
    transaction_links = relationship("WorkslipTransactionLink", back_populates="workslip_item", cascade="all, delete-orphan")


class WorkslipTransactionLink(Base):
    """Links workslip lines to underlying handling transactions; enforces zero duplicate / over-inclusion."""
    __tablename__ = "workslip_transaction_links"

    id = Column(Integer, primary_key=True, index=True)
    workslip_id = Column(Integer, ForeignKey("workslips.id", ondelete="CASCADE"), nullable=False, index=True)
    workslip_item_id = Column(Integer, ForeignKey("workslip_items.id", ondelete="CASCADE"), nullable=False, index=True)
    handling_transaction_id = Column(Integer, ForeignKey("handling_transactions.id"), nullable=False, index=True)
    original_bags = Column(Integer, nullable=False)
    included_bags = Column(Integer, nullable=False)
    included_weight_mt = Column(Numeric(14, 4), default=Decimal("0.0000"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    workslip_item = relationship("WorkslipItem", back_populates="transaction_links")
    handling_transaction = relationship("HandlingTransaction")


# ---------------------------------------------------------------------------
# 9. CONTRACTOR BILLING & PAYMENTS
# ---------------------------------------------------------------------------

class Bill(Base):
    __tablename__ = "bills"

    id = Column(Integer, primary_key=True, index=True)
    bill_number = Column(String(60), unique=True, nullable=False, index=True)
    bill_date = Column(Date, nullable=False, index=True)
    bill_type = Column(String(40), default="REGULAR", nullable=False)  # REGULAR, SUPPLEMENTARY, FINAL
    contractor_id = Column(Integer, ForeignKey("contractors.id"), nullable=False, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id"), nullable=False, index=True)
    depot_id = Column(Integer, ForeignKey("depots.id"), nullable=False, index=True)
    billing_period_from = Column(Date, nullable=False)
    billing_period_to = Column(Date, nullable=False)
    gross_amount = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    gst_percent = Column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    gst_amount = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    tds_percent = Column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    tds_amount = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    other_statutory_deductions = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    authorized_recoveries = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    penalties = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    previous_adjustments = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    net_payable_amount = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    paid_amount = Column(Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    status = Column(String(30), default="DRAFT", nullable=False, index=True)
    # DRAFT, UNDER_VERIFICATION, RETURNED, APPROVED, SUBMITTED_FOR_PAYMENT, PARTIALLY_PAID, PAID, CANCELLED
    remarks = Column(Text, nullable=True)
    revision_history = Column(JSON, default=list, nullable=False)
    prepared_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    approved_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    version = Column(Integer, default=1, nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    contractor = relationship("Contractor")
    contract = relationship("Contract")
    depot = relationship("Depot")
    items = relationship("BillItem", back_populates="bill", cascade="all, delete-orphan")
    workslip_links = relationship("BillWorkslipLink", back_populates="bill", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="bill", cascade="all, delete-orphan")


class BillItem(Base):
    __tablename__ = "bill_items"

    id = Column(Integer, primary_key=True, index=True)
    bill_id = Column(Integer, ForeignKey("bills.id", ondelete="CASCADE"), nullable=False, index=True)
    schedule_item_number = Column(String(50), nullable=True)
    activity_description = Column(Text, nullable=False)
    unit_of_measurement = Column(String(40), nullable=False)
    quantity = Column(Numeric(14, 4), nullable=False)
    distance_km = Column(Numeric(10, 3), nullable=True)
    rate = Column(Numeric(14, 4), nullable=False)
    amount = Column(Numeric(16, 2), nullable=False)

    bill = relationship("Bill", back_populates="items")


class BillWorkslipLink(Base):
    __tablename__ = "bill_workslip_links"

    id = Column(Integer, primary_key=True, index=True)
    bill_id = Column(Integer, ForeignKey("bills.id", ondelete="CASCADE"), nullable=False, index=True)
    workslip_id = Column(Integer, ForeignKey("workslips.id"), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    bill = relationship("Bill", back_populates="workslip_links")
    workslip = relationship("Workslip")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    bill_id = Column(Integer, ForeignKey("bills.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_date = Column(Date, nullable=False)
    amount = Column(Numeric(16, 2), nullable=False)
    payment_reference = Column(String(120), nullable=False)
    payment_mode = Column(String(40), default="NEFT/RTGS", nullable=False)
    remarks = Column(Text, nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    bill = relationship("Bill", back_populates="payments")


# ---------------------------------------------------------------------------
# 10. ATTACHMENTS, APPEND-ONLY AUDIT LOGS & APP SETTINGS
# ---------------------------------------------------------------------------

class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String(50), nullable=False, index=True)  # OPERATION, TRANSACTION, WORKSLIP, BILL, CONTRACT, TRUCK_TRIP
    entity_id = Column(Integer, nullable=False, index=True)
    file_name = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    uploaded_at = Column(DateTime, default=utcnow, nullable=False)


class AuditLog(Base):
    """Append-only immutable audit trail; field users have zero read/write/delete access."""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    username = Column(String(64), nullable=True)
    action = Column(String(60), nullable=False, index=True)
    entity_type = Column(String(60), nullable=False, index=True)
    entity_id = Column(String(64), nullable=True)
    previous_value = Column(JSON, nullable=True)
    updated_value = Column(JSON, nullable=True)
    reason = Column(Text, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)


class AppSetting(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(80), unique=True, nullable=False)
    value = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


Index("ix_ht_op_activity", HandlingTransaction.operation_id, HandlingTransaction.activity_type_id)
Index("ix_wtl_txn_active", WorkslipTransactionLink.handling_transaction_id, WorkslipTransactionLink.is_active)
Index("ix_bwl_ws_active", BillWorkslipLink.workslip_id, BillWorkslipLink.is_active)
