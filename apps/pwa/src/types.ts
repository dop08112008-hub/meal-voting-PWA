export interface Member {
  id: string;
  name: string;
  role_label: string;
  avatar_emoji: string;
  is_default_cook?: boolean;
}

export interface Dish {
  id: string;
  name: string;
  category: "man" | "canh" | "xao" | "don";
  tags: string[];
  prep_minutes: number;
  is_vegetarian: boolean;
  spicy_level: number;
  description: string;
  is_custom: boolean;
  created_by_member_id?: string | null;
}

export interface DishBrief {
  id: string;
  name: string;
  category: "man" | "canh" | "xao" | "don";
  tags: string[];
  prep_minutes: number;
  is_vegetarian: boolean;
}

export interface SuggestedMenu {
  menu_id: string;
  title: string;
  menu_type: "combo" | "single";
  dishes: DishBrief[];
  dish_ids: string[];
  score: number;
  prep_minutes: number;
  model_variant: string;
  is_custom: boolean;
  reason: string;
  rank_position?: number;
  vote_count: number;
  voters: Member[];
  proposed_by?: string;
}

export interface CheckinItem {
  member_id: string;
  member_name: string;
  avatar_emoji: string;
  status: "eating" | "not_eating" | "late" | "pending";
  eta_time?: string | null;
  updated_at?: string | null;
}

export interface MealSession {
  id: string;
  household_id: string;
  meal_date: string;
  meal_slot: "lunch" | "dinner";
  status: "open" | "awaiting_cook" | "finalized";
  cook_member_id: string | null;
  cook?: Member | null;
  voting_enabled: boolean;
  cook_mode: "undecided" | "announce" | "suggestions" | "voting";
  weather: {
    city?: string;
    temp_c?: number;
    humidity?: number;
    rain_mm?: number;
    bucket?: string;
    label?: string;
  };
  lunar: {
    solar_date?: string;
    weekday?: string;
    lunar_day?: number;
    lunar_month?: number;
    is_mung_1?: boolean;
    is_ram?: boolean;
    is_vegetarian_day?: boolean;
    holiday_name?: string | null;
    label?: string;
  };
  suggested_menus: SuggestedMenu[];
  checkins: CheckinItem[];
  headcount: {
    eating: number;
    late: number;
    not_eating: number;
    pending: number;
  };
  total_eating: number;
  final_menu?: {
    menu_id: string;
    title: string;
    dish_ids: string[];
    confirmed_by_member_id: string;
    confirmation_mode: "accepted_suggestion" | "cook_override" | "cook_announced";
    confirmed_at?: string | null;
  } | null;
  confirmation_meta?: {
    was_tie_or_no_votes: boolean;
    resolution_note: string;
    suggested_top1_menu_id: string;
  };
}

export interface MealHistoryItem {
  id: string;
  meal_date: string;
  meal_slot: "lunch" | "dinner";
  final_menu_title: string;
  final_dish_ids: string[];
  confirmation_mode: string;
  confirmed_by_member_id: string;
  confirmed_at?: string | null;
}
