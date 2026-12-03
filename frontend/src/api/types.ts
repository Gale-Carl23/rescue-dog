export type Condition =
  | "injured"
  | "sick"
  | "trapped"
  | "abandoned"
  | "stray"
  | "puppy_litter"
  | "aggressive"
  | "other";
export type Urgency = "low" | "medium" | "high" | "critical";
export type DogSize = "" | "small" | "medium" | "large";
export type ReportStatus =
  | "open"
  | "claimed"
  | "en_route"
  | "rescue_pending"
  | "rescued"
  | "not_found"
  | "duplicate"
  | "closed";

export interface User {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  role: "reporter" | "rescuer";
  email_verified: boolean;
  is_verified_rescuer: boolean;
  is_staff: boolean;
  organization: string;
  base_latitude: string | null;
  base_longitude: string | null;
  service_radius_km: number;
}

export interface PublicUser {
  id: number;
  display_name: string;
  organization: string;
}

export interface ContactUser extends PublicUser {
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
}

interface ReportLocation {
  latitude: string;
  longitude: string;
  address_text: string;
  landmark: string;
  location_accuracy_m: number | null;
  location_is_approximate: boolean;
  distance_km: number | null;
}

export interface ReportListItem extends ReportLocation {
  id: string;
  condition: Condition;
  urgency: Urgency;
  status: ReportStatus;
  dog_size: DogSize;
  description: string;
  thumbnail: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReportPhoto {
  id: number;
  image: string;
  thumbnail: string;
  created_at: string;
}

export interface ReportUpdate {
  id: number;
  author: PublicUser | null;
  note: string;
  status_from: ReportStatus | "";
  status_to: ReportStatus | "";
  photo: string | null;
  created_at: string;
}

export interface RescueProof {
  id: number;
  author: PublicUser | null;
  note: string;
  photo: string;
  created_at: string;
}

export interface ReportDetail extends ReportLocation {
  id: string;
  description: string;
  condition: Condition;
  urgency: Urgency;
  dog_size: DogSize;
  color_markings: string;
  status: ReportStatus;
  reporter: PublicUser;
  reporter_contact: ContactUser | null;
  claimed_by: PublicUser | null;
  claimed_at: string | null;
  rescued_at: string | null;
  rescue_reported_at: string | null;
  rescue_proof: RescueProof | null;
  photos: ReportPhoto[];
  updates: ReportUpdate[];
  is_hidden: boolean;
  created_at: string;
  updated_at: string;
  permissions: {
    is_owner: boolean;
    is_handler: boolean;
    can_edit: boolean;
    can_claim: boolean;
    can_unclaim: boolean;
    can_post_update: boolean;
    can_flag: boolean;
    can_report_rescue: boolean;
    can_review_rescue: boolean;
  };
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
