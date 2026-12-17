export interface SegmentValue {
  kg: number | null;
  percent: number | null;
}

export interface Segments {
  muscle: Record<string, SegmentValue>;
  fat: Record<string, SegmentValue>;
}

export interface Measurement {
  id: number;
  measured_at: string;
  weight_kg: number;
  muscle_mass_kg: number;
  body_fat_pct: number;
  body_fat_kg: number | null;
  water_kg: number | null;
  protein_kg: number | null;
  bone_kg: number | null;
  visceral_fat: number | null;
  bmi: number | null;
  lean_mass_kg: number | null;
  bmr_kcal: number | null;
  daily_calories_kcal: number | null;
  ideal_weight_kg: number | null;
  inbody_score: number | null;
  height_cm: number | null;
  age: number | null;
  segments: Segments | null;
  source_filename: string | null;
  created_at: string | null;
}

export type Sex = "male" | "female";

export interface User {
  id: number;
  email: string | null;
  display_name: string;
  avatar_url: string | null;
  sex: Sex | null;
  birth_date: string | null;
  partner_id: number | null;
  goal_weight_kg: number | null;
  goal_body_fat_pct: number | null;
  goal_muscle_mass_kg: number | null;
  friend_code: string;
  has_password: boolean;
  email_verified: boolean;
  is_admin: boolean;
}

export interface PdfJob {
  id: string;
  status: "pending" | "running" | "done" | "error" | "confirmation";
  error: string | null;
  error_code: string | null;
  error_details: unknown;
  measurement_id: number | null;
  measurement: Measurement | null;
}

export interface AdminUser {
  id: number;
  email: string | null;
  display_name: string;
  avatar_url: string | null;
  sex: Sex | null;
  friend_code: string;
  email_verified: boolean;
  is_admin: boolean;
  created_at: string;
}

export interface AdminSession {
  created_at: string;
  expires_at: number;
  ip: string | null;
  user_agent: string | null;
}

export interface LoginEvent {
  id: number;
  user_id: number | null;
  email: string | null;
  display_name: string | null;
  ip: string | null;
  user_agent: string | null;
  success: boolean;
  method: string;
  reason: string | null;
  created_at: string;
}

export interface AdminUserDetails {
  user: User;
  sessions: AdminSession[];
  measurements_count: number;
  recent_logins: LoginEvent[];
}

export interface ChatAttachment {
  id: number;
  kind: "image" | "video" | string;
  mime: string;
  width: number | null;
  height: number | null;
  size_bytes: number;
  url: string;
  view_once?: boolean;
  duration_ms?: number | null;
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  sender_id: number;
  sender_name: string;
  text: string | null;
  attachment: ChatAttachment | null;
  edited_at?: string | null;
  created_at: string;
  mine: boolean;
}

export interface ChatMessagePage {
  messages: ChatMessage[];
  has_more: boolean;
}

export interface ChatPeer {
  id: number;
  display_name: string;
  avatar_url: string | null;
}

export interface ChatConversation {
  id: number;
  peer: ChatPeer;
  last_message: string | null;
  last_message_at: string | null;
  unread: number;
}

export interface ProfileUpdateResult {
  user: User;
  email_changed: boolean;
  verification_sent: boolean;
  verification_url: string | null;
}

export interface AuthProviders {
  email: boolean;
  invite_required: boolean;
}

export interface RegisterResult {
  detail: string;
  email_sent: boolean;
  verification_url: string | null;
  auto_login?: boolean;
}

export interface ProgressInsight {
  available: boolean;
  cached: boolean;
  stale: boolean;
  summary: string | null;
  highlights: string[];
  next_steps: string[];
  generated_at: string | null;
  error: string | null;
}

export interface NotificationSettings {
  new_report: boolean;
  inactivity: boolean;
  goals: boolean;
  training: boolean;
  messages: boolean;
  training_time: string;
  training_days: number[];
  training_schedule?: Record<number, string> | null;
  training_times: Record<number, string>;
  push_available: boolean;
  push_subscriptions: number;
  vapid_public_key: string | null;
}

export interface FriendMainMetrics {
  measured_at: string;
  weight_kg: number;
  muscle_mass_kg: number;
  body_fat_pct: number;
  visceral_fat: number | null;
  bmi: number | null;
  inbody_score: number | null;
}

export interface Friend {
  id: number;
  display_name: string;
  avatar_url: string | null;
  sex?: Sex | null;
  latest: FriendMainMetrics | null;
  weight_delta: number | null;
  muscle_delta: number | null;
  fat_delta: number | null;
}

export interface FriendRequestItem {
  request_id: number;
  user_id: number;
  display_name: string;
  avatar_url: string | null;
  created_at: string;
}

export interface FriendRequests {
  incoming: FriendRequestItem[];
  outgoing: FriendRequestItem[];
}

export interface FriendProgress {
  friend: {
    id: number;
    display_name: string;
    avatar_url: string | null;
    sex?: Sex | null;
  };
  latest: FriendMainMetrics | null;
  series: FriendMainMetrics[];
}

export type MetricKey =
  | "weight_kg"
  | "muscle_mass_kg"
  | "body_fat_pct"
  | "body_fat_kg"
  | "water_kg"
  | "visceral_fat"
  | "bmi"
  | "lean_mass_kg"
  | "bmr_kcal"
  | "inbody_score";

export type BodyMode = "muscle" | "fat";
export type RangeKey = "all" | "6m" | "1y";
export type Route =
  | "overview"
  | "charts"
  | "body"
  | "friends"
  | "import"
  | "chats"
  | "profile"
  | "admin";
export type Theme = "light" | "dark";

export interface AppContext {
  readonly measurements: Measurement[];
  readonly user: User;
  reload(): Promise<Measurement[]>;
  reloadUser(): Promise<User | null>;
  updateUser(user: User): void;
  rerender(): void;
  navigate(route: Route): void;
  toast(message: string, kind?: "success" | "error"): void;
}
