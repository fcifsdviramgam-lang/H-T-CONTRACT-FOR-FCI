from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Any
from pydantic import BaseModel, Field, field_validator, model_validator, ValidationInfo


class ValidatedModel(BaseModel):
    @field_validator("*")
    @classmethod
    def supported_integer(cls, value):
        if isinstance(value, int) and not isinstance(value, bool) and not -2147483648 <= value <= 2147483647:
            raise ValueError("This value exceeds the supported integer range.")
        return value

    @field_validator("*", mode="before")
    @classmethod
    def normalize_text(cls, value, info: ValidationInfo):
        if isinstance(value, str):
            if "password" in info.field_name:
                if len(value.encode("utf-8")) > 72:
                    raise ValueError("Passwords must be at most 72 UTF-8 bytes for bcrypt.")
                return value
            value = value.strip()
            limits = {"username": 64, "full_name": 150, "email": 150, "phone": 20, "idempotency_key": 128, "source_location": 150, "destination_location": 150, "shift": 20, "status": 30, "remarks": 4000, "payment_reference": 120}
            if info.field_name in limits and len(value) > limits[info.field_name]:
                raise ValueError("This value exceeds the supported field length.")
            if not value and cls.model_fields[info.field_name].annotation is str:
                raise ValueError("This field cannot be blank.")
            upper_fields = {"operation_kind", "operation_subtype", "category", "status", "shift", "role_code", "rate_mode", "unit_of_measurement", "rounding_rule"}
            if info.field_name in upper_fields:
                value = value.upper()
        return value

    @model_validator(mode="after")
    def validate_ranges(self):
        for start, end in [("commencement_date", "expiry_date"), ("effective_from", "effective_to"), ("billing_period_from", "billing_period_to"), ("period_from", "period_to"), ("start_time", "end_time"), ("start_time", "completion_time"), ("in_time", "out_time")]:
            a, b = getattr(self, start, None), getattr(self, end, None)
            if a is not None and b is not None:
                try:
                    if b < a:
                        raise ValueError(f"{end} must be on or after {start}.")
                except TypeError:
                    raise ValueError("Use consistent time zones for start and completion times.")
        for field in ("gst_percent", "tds_percent", "default_gst_percent", "default_tds_percent"):
            value = getattr(self, field, None)
            if value is not None and not Decimal("0") <= value <= Decimal("100"):
                raise ValueError(f"{field} must be between 0 and 100.")
        rate_mode = getattr(self, "rate_mode", None)
        if rate_mode is not None and rate_mode not in {"FIXED", "SOR_PERCENT", "SOR_OF_PERCENT"}:
            raise ValueError("Unsupported rate mode.")
        adjustment = getattr(self, "sor_percent_adjustment", None)
        if adjustment is not None and adjustment < (-100 if rate_mode != "SOR_OF_PERCENT" else 0):
            raise ValueError("Rate percentage cannot produce a negative effective rate.")
        unit = getattr(self, "unit_of_measurement", None)
        if unit is not None and unit not in {"PER_BAG", "PER_100_BAGS", "PER_1000_BAGS", "PER_QUINTAL", "PER_MT", "PER_10_MT", "PER_TRUCK", "PER_TRIP", "PER_MT_KM", "PER_WAGON", "CUSTOM"}:
            raise ValueError("Unsupported billing unit.")
        rounding = getattr(self, "rounding_rule", None)
        if rounding is not None and rounding not in {"NEAREST_PAISA", "NEAREST_RUPEE", "FLOOR_RUPEE"}:
            raise ValueError("Unsupported rounding rule.")
        if getattr(self, "damaged_bags", 0) is not None and getattr(self, "actual_bags", None) is not None and getattr(self, "damaged_bags", 0) > self.actual_bags:
            raise ValueError("Damaged bags cannot exceed actual bags.")
        if type(self).__name__ in {"AttendanceEntry", "BulkAttendanceRequest"} and self.status not in {"PRESENT", "ABSENT", "HALF_DAY"}:
            raise ValueError("Attendance status must be PRESENT, ABSENT or HALF_DAY.")
        return self


# ---- Auth & Users ----
class LoginRequest(ValidatedModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class ChangePasswordRequest(ValidatedModel):
    current_password: str = Field(min_length=4, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserLocationInput(ValidatedModel):
    depot_id: Optional[int] = None
    railway_siding_id: Optional[int] = None
    location_label: Optional[str] = None


class UserCreate(ValidatedModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=150)
    email: Optional[str] = None
    phone: Optional[str] = None
    temporary_password: str = Field(min_length=8, max_length=128)
    role_code: str = Field(default="FIELD_USER")
    module_permissions: List[str] = Field(default_factory=lambda: ["dashboard", "receipt", "issue", "labour", "truck"])
    locations: List[UserLocationInput] = Field(default_factory=list)


class UserUpdate(ValidatedModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: Optional[str] = None  # ACTIVE, INACTIVE, SUSPENDED
    module_permissions: Optional[List[str]] = None
    locations: Optional[List[UserLocationInput]] = None
    preferred_language: Optional[str] = None


class AdminResetPasswordRequest(ValidatedModel):
    new_temporary_password: str = Field(min_length=8, max_length=128)
    must_change_password: bool = True


# ---- Master Data ----
class DepotCreate(ValidatedModel):
    code: str
    name: str
    district: Optional[str] = None
    state: Optional[str] = None
    address: Optional[str] = None


class RailwaySidingCreate(ValidatedModel):
    code: str
    name: str
    station_name: str
    depot_id: Optional[int] = None


class GodownCreate(ValidatedModel):
    depot_id: int
    godown_number: str
    capacity_mt: Optional[Decimal] = None


class CommodityCreate(ValidatedModel):
    code: str
    name: str
    default_bag_weight_kg: Decimal = Decimal("50.000")


class ContractorCreate(ValidatedModel):
    code: str
    name: str
    gstin: Optional[str] = None
    pan: Optional[str] = None
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None


class ActivityTypeCreate(ValidatedModel):
    code: str
    name: str
    name_hi: Optional[str] = None
    category: str = "BOTH"
    is_composite: bool = False
    excludes_activity_codes: List[str] = Field(default_factory=list)
    default_billable: bool = False


# ---- Contracts & Rates ----
class ContractCreate(ValidatedModel):
    contract_number: str
    contractor_id: int
    contract_type: str = "HTC"
    depot_id: Optional[int] = None
    railway_siding_id: Optional[int] = None
    commencement_date: date
    expiry_date: date
    tender_reference: Optional[str] = None
    work_order_reference: Optional[str] = None
    sor_percentage_modifier: Decimal = Decimal("0.0000")
    default_gst_percent: Decimal = Decimal("0.000")
    default_tds_percent: Decimal = Decimal("0.000")
    rounding_rule: str = "NEAREST_PAISA"
    authorized_deductions_config: List[dict] = Field(default_factory=list)
    amendments_notes: Optional[str] = None


class ContractRateCreate(ValidatedModel):
    contract_id: int
    activity_type_id: int
    schedule_item_number: str
    description: str
    unit_of_measurement: str
    rate_mode: str = "FIXED"  # FIXED, SOR_PERCENT
    base_rate: Decimal = Field(ge=0)
    sor_percent_adjustment: Decimal = Decimal("0.0000")
    effective_from: date
    effective_to: Optional[date] = None
    is_billable: bool = True
    allow_with_composite: bool = False


class ContractRateRevise(ValidatedModel):
    new_base_rate: Decimal = Field(ge=0)
    sor_percent_adjustment: Decimal = Decimal("0.0000")
    effective_from: date
    reason: str = Field(min_length=3)


# ---- Operations, Rakes, Wagons ----
class OperationCreate(ValidatedModel):
    operation_kind: str  # RECEIPT, ISSUE
    operation_subtype: str
    operation_date: date
    depot_id: int
    railway_siding_id: Optional[int] = None
    contractor_id: int
    contract_id: int
    commodity_id: int
    variety: Optional[str] = None
    crop_year: Optional[str] = None
    consignor: Optional[str] = None
    consignee: Optional[str] = None
    destination: Optional[str] = None
    railway_receipt_number: Optional[str] = None
    movement_order_number: Optional[str] = None
    release_order_number: Optional[str] = None
    rake_number: Optional[str] = None
    railway_station: Optional[str] = None
    placement_datetime: Optional[datetime] = None
    planned_wagons: int = Field(default=0, ge=0)
    planned_trucks: int = Field(default=0, ge=0)
    expected_bags: int = Field(default=0, ge=0)
    expected_weight_mt: Decimal = Field(default=Decimal("0.0000"), ge=0)
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class WagonCreate(ValidatedModel):
    operation_id: int
    rake_id: Optional[int] = None
    wagon_number: str = Field(min_length=2, max_length=40)
    wagon_type: Optional[str] = "BCN"
    commodity_id: int
    expected_bags: int = Field(ge=0)
    expected_weight_mt: Decimal = Field(default=Decimal("0.0000"), ge=0)
    remarks: Optional[str] = None


class WagonUpdate(ValidatedModel):
    expected_version: int = Field(ge=1)
    actual_bags: Optional[int] = Field(default=None, ge=0)
    actual_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    damaged_bags: Optional[int] = Field(default=None, ge=0)
    start_time: Optional[datetime] = None
    completion_time: Optional[datetime] = None
    status: Optional[str] = None
    remarks: Optional[str] = None


# ---- Labour & Gangs ----
class LabourerCreate(ValidatedModel):
    labour_code: str
    full_name: str
    contractor_id: int
    mobile_number: Optional[str] = None
    category: str = "HANDLING_LABOUR"
    joining_date: Optional[date] = None
    current_gang_id: Optional[int] = None
    remarks: Optional[str] = None


class GangCreate(ValidatedModel):
    gang_code: str
    gang_name: str
    gang_leader_name: Optional[str] = None
    contractor_id: int
    assigned_depot_id: Optional[int] = None
    assigned_siding_id: Optional[int] = None
    total_labour_count: int = Field(default=0, ge=0)
    allow_subgroup_split: bool = False


class GangMemberTransfer(ValidatedModel):
    labourer_id: int
    target_gang_id: int
    is_temporary_transfer: bool = False
    remarks: Optional[str] = None


class AttendanceEntry(ValidatedModel):
    attendance_date: date
    shift: str = "DAY"
    labourer_id: int
    gang_id: Optional[int] = None
    status: str  # PRESENT, ABSENT, HALF_DAY
    in_time: Optional[datetime] = None
    out_time: Optional[datetime] = None
    overtime_hours: Decimal = Field(default=Decimal("0.00"), ge=0)
    remarks: Optional[str] = None


class BulkAttendanceRequest(ValidatedModel):
    attendance_date: date
    shift: str = "DAY"
    gang_id: int
    status: str = "PRESENT"
    in_time: Optional[datetime] = None
    out_time: Optional[datetime] = None
    remarks: Optional[str] = None


class GangAllocationCreate(ValidatedModel):
    operation_id: int
    gang_id: int
    subgroup_label: Optional[str] = None
    wagon_ids: List[int] = Field(default_factory=list)
    truck_ids: List[int] = Field(default_factory=list)
    godown_id: Optional[int] = None
    activity_type_id: int
    labour_count: int = Field(default=0, ge=0)
    planned_bags: int = Field(ge=0)
    actual_bags: int = Field(default=0, ge=0)
    start_time: Optional[datetime] = None
    completion_time: Optional[datetime] = None
    remarks: Optional[str] = None


class GangAllocationUpdate(ValidatedModel):
    actual_bags: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = None
    expected_updated_at: Optional[datetime] = None


# ---- Trucks & Trips ----
class TruckCreate(ValidatedModel):
    registration_number: str = Field(min_length=4, max_length=30)
    truck_type: Optional[str] = None
    capacity_mt: Optional[Decimal] = Field(default=None, ge=0)
    capacity_bags: Optional[int] = Field(default=None, ge=0)
    owner_transporter: Optional[str] = None
    driver_name: Optional[str] = None
    driver_contact: Optional[str] = None
    contractor_id: int
    document_validity_notes: Optional[str] = None
    remarks: Optional[str] = None

    @field_validator("registration_number")
    @classmethod
    def normalize_reg(cls, v: str) -> str:
        return v.strip().upper().replace(" ", "")


class TruckTripCreate(ValidatedModel):
    trip_date: date
    truck_id: int
    operation_id: int
    wagon_id: Optional[int] = None
    godown_id: Optional[int] = None
    commodity_id: int
    source_location: str
    destination_location: str
    bags_loaded: int = Field(default=0, ge=0)
    bags_unloaded: int = Field(default=0, ge=0)
    gross_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    tare_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    net_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    loading_gang_id: Optional[int] = None
    unloading_gang_id: Optional[int] = None
    arrival_time: Optional[datetime] = None
    loading_start_time: Optional[datetime] = None
    loading_completion_time: Optional[datetime] = None
    departure_time: Optional[datetime] = None
    destination_arrival_time: Optional[datetime] = None
    unloading_completion_time: Optional[datetime] = None
    trip_distance_km: Optional[Decimal] = Field(default=None, ge=0)
    status: str = "ASSIGNED"
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class TruckTripUpdate(ValidatedModel):
    expected_updated_at: Optional[datetime] = None
    bags_loaded: Optional[int] = Field(default=None, ge=0)
    bags_unloaded: Optional[int] = Field(default=None, ge=0)
    gross_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    tare_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    net_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    status: Optional[str] = None
    discrepancy_notes: Optional[str] = None
    remarks: Optional[str] = None


# ---- Universal Handling Transaction & Physical Movement ----
class HandlingTransactionCreate(ValidatedModel):
    operation_id: int
    transaction_date: date
    shift: str = "DAY"
    source_location: str
    destination_location: str
    wagon_id: Optional[int] = None
    truck_id: Optional[int] = None
    truck_trip_id: Optional[int] = None
    godown_id: Optional[int] = None
    stack_number: Optional[str] = None
    gang_id: Optional[int] = None
    labour_count: int = Field(default=0, ge=0)
    activity_type_id: int
    planned_bags: int = Field(default=0, ge=0)
    actual_bags: int = Field(ge=0)
    weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    distance_km: Optional[Decimal] = Field(default=None, ge=0)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    record_physical_movement: bool = False
    damaged_bags: int = Field(default=0, ge=0)
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class HandlingTransactionUpdate(ValidatedModel):
    expected_version: Optional[int] = Field(default=None, ge=1)
    actual_bags: Optional[int] = Field(default=None, ge=0)
    weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    remarks: Optional[str] = None


class AuthorizedCorrectionRequest(ValidatedModel):
    expected_version: Optional[int] = Field(default=None, ge=1)
    actual_bags: int = Field(ge=0)
    weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    remarks: Optional[str] = None
    reason: str = Field(min_length=5)


class ApprovalActionRequest(ValidatedModel):
    action: str  # SUBMITTED, VERIFIED, APPROVED, RETURNED, LOCKED
    remarks: Optional[str] = None


# ---- Workslips ----
class WorkslipGenerateRequest(ValidatedModel):
    workslip_date: date
    contractor_id: int
    contract_id: int
    depot_id: int
    railway_siding_id: Optional[int] = None
    operation_id: Optional[int] = None
    operation_kind: str = "COMBINED"
    period_from: Optional[date] = None
    period_to: Optional[date] = None
    transaction_ids: Optional[List[int]] = None
    partial_quantities: Optional[dict[int, int]] = None  # {txn_id: bags_to_include}
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class WorkslipStatusAction(ValidatedModel):
    status: str
    reason: Optional[str] = None


# ---- Bills ----
class BillGenerateRequest(ValidatedModel):
    bill_date: date
    bill_type: str = "REGULAR"
    contractor_id: int
    contract_id: int
    depot_id: int
    billing_period_from: date
    billing_period_to: date
    workslip_ids: List[int] = Field(min_length=1)
    gst_percent: Optional[Decimal] = None
    tds_percent: Optional[Decimal] = None
    other_statutory_deductions: Decimal = Field(default=Decimal("0.00"), ge=0)
    authorized_recoveries: Decimal = Field(default=Decimal("0.00"), ge=0)
    penalties: Decimal = Field(default=Decimal("0.00"), ge=0)
    previous_adjustments: Decimal = Decimal("0.00")
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class BillStatusAction(ValidatedModel):
    status: str
    reason: Optional[str] = None


class PaymentRecordRequest(ValidatedModel):
    payment_date: date
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    payment_reference: str = Field(min_length=2)
    payment_mode: str = "NEFT/RTGS"
    remarks: Optional[str] = None


# ---- AI Query ----
class AIQueryRequest(ValidatedModel):
    question: str = Field(min_length=2, max_length=500)
