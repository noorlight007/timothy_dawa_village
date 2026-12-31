export type Role = "owner" | "admin";
export type Floor = "ground_floor" | "first_floor";
export type AvailabilityStatus = "open" | "paused";
export type BookingStatus = "open" | "confirmed" | "cancelled";
export type BookingSource = "whatsapp" | "manual";

export interface AdminUser {
  id: number;
  name: string;
  email: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface HotelProfile {
  villa_name: string;
  address: string;
  google_location: string;
  openstreetmap_location: string;
  opening_hours: string;
  whatsapp_business_number: string;
  admin_notification_numbers: string[];
  about: string;
  social_links: string[];
  updated_at: string;
}

export interface Room {
  id: number;
  room_name: string;
  floor: Floor;
  description: string;
  images: string[];
  price_per_night: string | null;
  max_guests: number;
  is_bookable: boolean;
  availability_status: AvailabilityStatus;
  is_active: boolean;
  active_bookings_count: number;
  created_at: string;
  updated_at: string;
}

export interface Booking {
  id: string;
  booked_by_user_id: number | null;
  whatsapp_number: string | null;
  created_by_admin_id: number | null;
  created_by_admin_name: string | null;
  source: BookingSource;
  guest_name: string;
  contact_number: string;
  check_in: string;
  check_out: string;
  nights: number;
  adults: number;
  children: number;
  room_ids: number[];
  room_names: string[];
  rooms: Room[];
  special_requests: string;
  dining_preferences: string;
  allergies: string;
  total_price: string | null;
  status: BookingStatus;
  created_at: string;
  updated_at: string;
}

export interface DashboardStats {
  rooms_total: number;
  rooms_open: number;
  rooms_paused: number;
  bookings_total: number;
  bookings_open: number;
  bookings_confirmed: number;
  bookings_cancelled: number;
  total_revenue: string;
  whatsapp_contacts: number;
  unread_messages: number;
  upcoming_check_ins: Booking[];
  recent_bookings: Booking[];
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface LoginResponse {
  access: string;
  refresh: string;
  user: AdminUser;
}

export type WhatsAppMessageRole = "user" | "bot" | "admin";

export interface WhatsAppContact {
  id: number;
  wp_name: string;
  wp_number: string;
  unread_message_count: number;
  auto_bot_reply: boolean;
  last_user_message_datetime: string | null;
  last_message_preview: string | null;
  last_message_role: WhatsAppMessageRole | null;
  last_message_at: string | null;
  messages_count: number;
  created_at: string;
  updated_at: string;
}

export interface WhatsAppMessage {
  id: number;
  role: WhatsAppMessageRole;
  content: string;
  created_at: string;
}

export interface WhatsAppConfig {
  business_number: string;
  admin_notification_numbers: string[];
  booking_notify_number_configured: boolean;
  booking_notify_template_name: string;
  admin_connect_notify_template_name: string;
  graph_version: string;
  webhook_url: string;
  credentials_configured: boolean;
  deepseek_configured: boolean;
  verify_token_configured: boolean;
}

export interface ReportTrendPoint {
  period: string;
  revenue: string;
  bookings: number;
  cancelled: number;
}

export interface ReportSourceBreakdown {
  source: BookingSource;
  count: number;
  revenue: string;
}

export interface ReportRoomPerformance {
  room_id: number;
  room_name: string;
  floor: Floor;
  availability_status: AvailabilityStatus;
  bookings_count: number;
  nights_booked: number;
  revenue: string;
}

export interface DashboardReport {
  range_label: string;
  start_date: string | null;
  end_date: string;
  total_revenue: string;
  confirmed_revenue: string;
  open_revenue: string;
  bookings_total: number;
  bookings_confirmed: number;
  bookings_open: number;
  bookings_cancelled: number;
  cancellation_rate: number;
  average_booking_value: string;
  average_nights: number;
  total_room_nights: number;
  occupancy_rate: number;
  trend: ReportTrendPoint[];
  by_source: ReportSourceBreakdown[];
  room_performance: ReportRoomPerformance[];
}

export type WhatsAppMediaType = "image" | "video" | "audio" | "document";

export interface WhatsAppTemplate {
  id: number;
  template_name: string;
  template_language: string;
  template_parameters: unknown;
  created_at: string;
}

export interface LastMessageTimeframe {
  wp_number: string;
  timeframe_minutes: number;
  is_within_timeframe: boolean;
}

export interface UnreadCounts {
  total_unread_messages: number;
  contacts_with_unread: number;
  unread_booking_notifications: number;
}

export interface BookingNotification {
  id: number;
  booking_id: string | null;
  event_type: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface ActiveStays {
  today: string;
  in_house_count: number;
  checking_in_today_count: number;
  checking_out_today_count: number;
  upcoming_count: number;
  pending_confirmation_count: number;
  in_house_stays: Booking[];
  checking_in_today: Booking[];
  checking_out_today: Booking[];
  pending_stays: Booking[];
}

export interface CalendarDay {
  date: string;
  state: "booked" | "pending" | "available" | "paused";
  booking_id: string | null;
  guest_name: string | null;
}

export interface BookingCalendar {
  today: string;
  summary: {
    confirmed_bookings: number;
    pending_bookings: number;
    available_room_nights: number;
    occupancy_rate: number;
  };
  rooms: { room_id: number; room_name: string; floor: Floor; days: CalendarDay[] }[];
}

export type RoomLiveStatus = "available" | "occupied" | "pending_occupied" | "paused";

export interface RoomStay {
  booking_id: string;
  guest_name: string;
  check_in: string;
  check_out: string;
  total_nights: number;
  stay_day_number: number;
}

export interface AvailabilityBoardRoom extends Room {
  live_status: RoomLiveStatus;
  available_from: string | null;
  free_until: string | null;
  current_stay: RoomStay | null;
  is_available_for_requested_dates: boolean;
  unavailable_reason: "paused" | "date_conflict" | null;
  conflicting_bookings: RoomStay[];
}

export interface AvailabilityBoard {
  today: string;
  requested_check_in: string | null;
  requested_check_out: string | null;
  requested_nights: number | null;
  summary: {
    rooms_total: number;
    rooms_paused: number;
    rooms_occupied_today: number;
    rooms_available_today: number;
    rooms_available_for_requested_dates: number;
  };
  rooms: AvailabilityBoardRoom[];
}
