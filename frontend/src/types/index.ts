export type UserRole = "ADMIN" | "FIELD_USER";
export type Language = "en" | "hi";

export interface AuthUser {
  id: number;
  username: string;
  full_name: string;
  email?: string;
  phone?: string;
  role: UserRole;
  role_name: string;
  status: string;
  must_change_password: boolean;
  module_permissions: string[];
  preferred_language: string;
  locations: Array<{
    id: number;
    depot_id?: number;
    depot_name?: string;
    railway_siding_id?: number;
    siding_name?: string;
    location_label?: string;
  }>;
}

export interface DashboardSummary {
  date: string;
  kpis: {
    today_receipt_bags: number;
    today_issue_bags: number;
    total_quantity_handled_mt: string;
    active_railway_rakes: number;
    total_wagons: number;
    completed_wagons: number;
    pending_wagons: number;
    trucks_available: number;
    trucks_under_loading: number;
    trucks_under_unloading: number;
    completed_truck_trips: number;
    available_labour_gangs: number;
    engaged_labour_gangs: number;
    total_labour_attendance: number;
    pending_operational_approvals: number;
    pending_workslips: number;
    generated_workslips: number;
    pending_contractor_bills: number;
    approved_contractor_bills: number;
    total_bill_amount: string;
  };
  operation_wise_expenditure: Record<string, string>;
}

export interface MasterBundle {
  depots: Array<{ id: number; code: string; name: string; district?: string; state?: string }>;
  sidings: Array<{ id: number; code: string; name: string; station_name: string; depot_id?: number | null }>;
  godowns: Array<{ id: number; depot_id: number; godown_number: string; capacity_mt?: string }>;
  commodities: Array<{ id: number; code: string; name: string; default_bag_weight_kg: string }>;
  contractors: Array<{ id: number; code: string; name: string; gstin?: string }>;
  contracts: Array<{ id: number; contract_number: string; contractor_id: number; contractor_name?: string; contract_type: string; depot_id?: number | null; is_active?: boolean; commencement_date: string; expiry_date: string; default_gst_percent: string; default_tds_percent: string; rounding_rule: string }>;
  activityTypes: Array<{ id: number; code: string; name: string; name_hi?: string; category: string; is_composite: boolean }>;
}

export interface OfflineDraftItem {
  ownerId?: string;
  id: string;
  endpoint: string;
  method: "POST" | "PATCH";
  payload: Record<string, unknown>;
  label: string;
  createdAt: string;
}
