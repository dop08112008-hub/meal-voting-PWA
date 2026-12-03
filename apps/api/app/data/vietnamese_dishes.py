import math
from typing import TypedDict


class DishSeedItem(TypedDict):
    id: str
    name: str
    category: str  # man | canh | xao | don
    tags: list[str]
    prep_minutes: int
    is_vegetarian: bool
    spicy_level: int
    description: str


def compute_dish_embedding(
    category: str,
    tags: list[str],
    prep_minutes: int,
    is_vegetarian: bool,
    spicy_level: int,
) -> list[float]:
    """
    Deterministic 16-dimensional normalized dish feature vector:
    [0..3]: category one-hot (man, canh, xao, don)
    [4]: hot_weather
    [5]: rainy_cold
    [6]: all_weather
    [7]: quick (prep <= 20 min or quick tag)
    [8]: kids_friendly
    [9]: is_vegetarian / chay
    [10]: spicy_norm (0..1)
    [11]: seafood
    [12]: pork_beef_poultry
    [13]: soup_broth (canh or noodle soup)
    [14]: prep_time_norm
    [15]: comfort_richness
    """
    tag_set = set(tags)
    vec = [
        1.0 if category == "man" else 0.0,
        1.0 if category == "canh" else 0.0,
        1.0 if category == "xao" else 0.0,
        1.0 if category == "don" else 0.0,
        1.0 if "hot_weather" in tag_set else 0.0,
        1.0 if "rainy_cold" in tag_set else 0.0,
        1.0 if "all_weather" in tag_set else 0.0,
        1.0 if ("quick" in tag_set or prep_minutes <= 20) else 0.0,
        1.0 if "kids_friendly" in tag_set else 0.0,
        1.0 if (is_vegetarian or "chay" in tag_set) else 0.0,
        min(max(spicy_level, 0), 3) / 3.0,
        1.0 if "seafood" in tag_set else 0.0,
        1.0 if "meat" in tag_set else 0.0,
        1.0 if (category == "canh" or "broth" in tag_set) else 0.0,
        min(max(prep_minutes, 5), 90) / 90.0,
        1.0 if ("comfort" in tag_set or "rainy_cold" in tag_set) else 0.3,
    ]
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


VIETNAMESE_DISHES: list[DishSeedItem] = [
    # ==================== MÓN MẶN (32 món) ====================
    {"id": "dish_001", "name": "Thịt kho tàu trứng cút", "category": "man", "tags": ["all_weather", "kids_friendly", "meat", "comfort"], "prep_minutes": 45, "is_vegetarian": False, "spicy_level": 0, "description": "Thịt ba chỉ kho mềm với nước dừa và trứng cút"},
    {"id": "dish_002", "name": "Cá lóc kho tộ", "category": "man", "tags": ["rainy_cold", "comfort", "seafood"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 1, "description": "Cá lóc kho tiêu nước mắm đậm đà ăn kèm cơm nóng"},
    {"id": "dish_003", "name": "Sườn non xào chua ngọt", "category": "man", "tags": ["all_weather", "kids_friendly", "meat"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 0, "description": "Sườn non chiên vàng sốt cà chua dứa chua ngọt"},
    {"id": "dish_004", "name": "Gà kho gừng sả", "category": "man", "tags": ["rainy_cold", "comfort", "meat"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 1, "description": "Thịt gà ta kho gừng ấm bụng hợp ngày mưa"},
    {"id": "dish_005", "name": "Trứng chiên thịt bằm", "category": "man", "tags": ["all_weather", "quick", "kids_friendly", "meat"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 0, "description": "Nhanh gọn, thơm béo hợp cả nhà"},
    {"id": "dish_006", "name": "Đậu hũ nhồi thịt sốt cà", "category": "man", "tags": ["all_weather", "kids_friendly", "meat"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 0, "description": "Đậu hũ non nhồi thịt bằm sốt cà chua sánh mịn"},
    {"id": "dish_007", "name": "Tôm rim mặn ngọt", "category": "man", "tags": ["all_weather", "quick", "kids_friendly", "seafood"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 0, "description": "Tôm tươi rim tỏi nước mắm óng ả"},
    {"id": "dish_008", "name": "Thịt luộc cà pháo mắm tôm", "category": "man", "tags": ["hot_weather", "quick", "meat"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 1, "description": "Thịt ba chỉ luộc thanh mát giải nhiệt ngày nắng"},
    {"id": "dish_009", "name": "Cá thu sốt cà chua", "category": "man", "tags": ["all_weather", "kids_friendly", "seafood"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 0, "description": "Cá thu chiên sơ sốt cà chua thì là"},
    {"id": "dish_010", "name": "Bò xào lúc lắc", "category": "man", "tags": ["all_weather", "quick", "meat"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 0, "description": "Thịt bò mềm xào ớt chuông hành tây"},
    {"id": "dish_011", "name": "Ba chỉ rang cháy cạnh", "category": "man", "tags": ["rainy_cold", "quick", "meat", "comfort"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 0, "description": "Ba chỉ áp chảo cháy cạnh thơm mùi hành khô"},
    {"id": "dish_012", "name": "Cá nục kho thơm", "category": "man", "tags": ["rainy_cold", "seafood", "comfort"], "prep_minutes": 40, "is_vegetarian": False, "spicy_level": 1, "description": "Cá nục kho nhừ cùng dứa ngọt thanh"},
    {"id": "dish_013", "name": "Chả trứng hấp thịt bằm", "category": "man", "tags": ["all_weather", "kids_friendly", "meat"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 0, "description": "Chả trứng mềm thơm bùi béo ăn cơm tấm hay cơm nhà"},
    {"id": "dish_014", "name": "Gà chiên nước mắm", "category": "man", "tags": ["all_weather", "kids_friendly", "meat"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 0, "description": "Cánh/đùi gà chiên giòn áo sốt nước mắm tỏi"},
    {"id": "dish_015", "name": "Mực xào dứa cần tây", "category": "man", "tags": ["hot_weather", "quick", "seafood"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 0, "description": "Mực giòn ngọt xào chua thanh không ngán"},
    {"id": "dish_016", "name": "Cá điêu hồng chiên giòn mắm xoài", "category": "man", "tags": ["hot_weather", "seafood"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 1, "description": "Cá chiên giòn rụm kèm gỏi xoài xanh chua ngọt"},
    {"id": "dish_017", "name": "Thịt băm chưng mắm tép", "category": "man", "tags": ["rainy_cold", "quick", "meat", "comfort"], "prep_minutes": 18, "is_vegetarian": False, "spicy_level": 1, "description": "Món mặn hao cơm đặc trưng ngày mưa lạnh"},
    {"id": "dish_018", "name": "Nem rán / Chả giò truyền thống", "category": "man", "tags": ["all_weather", "kids_friendly", "meat", "comfort"], "prep_minutes": 40, "is_vegetarian": False, "spicy_level": 0, "description": "Chả giò giòn rụm cuốn rau sống nước mắm chua ngọt"},
    {"id": "dish_019", "name": "Bò kho tiêu xanh", "category": "man", "tags": ["rainy_cold", "meat", "comfort"], "prep_minutes": 50, "is_vegetarian": False, "spicy_level": 2, "description": "Bò hầm mềm thơm nồng vị tiêu xanh"},
    {"id": "dish_020", "name": "Cá cơm kho lạc rang", "category": "man", "tags": ["rainy_cold", "quick", "seafood"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 1, "description": "Cá cơm giòn ngọt kho rim đậu phộng"},
    {"id": "dish_021", "name": "Đậu hũ sốt nấm đông cô (Chay)", "category": "man", "tags": ["all_weather", "chay", "quick", "kids_friendly"], "prep_minutes": 20, "is_vegetarian": True, "spicy_level": 0, "description": "Đậu hũ chiên vàng om nấm đông cô thanh đạm"},
    {"id": "dish_022", "name": "Nấm đùi gà kho tiêu (Chay)", "category": "man", "tags": ["rainy_cold", "chay", "quick", "comfort"], "prep_minutes": 20, "is_vegetarian": True, "spicy_level": 1, "description": "Nấm đùi gà dai ngọt kho tiêu đậm vị ngày Rằm"},
    {"id": "dish_023", "name": "Cà tím nhồi đậu hũ sốt tương (Chay)", "category": "man", "tags": ["all_weather", "chay"], "prep_minutes": 25, "is_vegetarian": True, "spicy_level": 0, "description": "Cà tím mềm béo thấm xì dầu và gừng"},
    {"id": "dish_024", "name": "Thịt kho măng tươi", "category": "man", "tags": ["rainy_cold", "meat", "comfort"], "prep_minutes": 40, "is_vegetarian": False, "spicy_level": 0, "description": "Ba chỉ kho cùng măng giòn thơm"},
    {"id": "dish_025", "name": "Tép đồng rang khế", "category": "man", "tags": ["hot_weather", "quick", "seafood"], "prep_minutes": 18, "is_vegetarian": False, "spicy_level": 0, "description": "Tép rang giòn chua dịu vị khế tươi"},
    {"id": "dish_026", "name": "Vịt om sấu", "category": "man", "tags": ["hot_weather", "meat", "comfort"], "prep_minutes": 45, "is_vegetarian": False, "spicy_level": 0, "description": "Vịt om sấu chua thanh ăn kèm bún hoặc cơm"},
    {"id": "dish_027", "name": "Sườn rim mặn ngọt", "category": "man", "tags": ["all_weather", "kids_friendly", "meat"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 0, "description": "Sườn non rim nước dừa đậm đà dễ ăn"},
    {"id": "dish_028", "name": "Trứng ốp la sốt xì dầu hành lá", "category": "man", "tags": ["all_weather", "quick", "kids_friendly", "chay"], "prep_minutes": 10, "is_vegetarian": True, "spicy_level": 0, "description": "Cứu cánh siêu tốc khi bận rộn"},
    {"id": "dish_029", "name": "Cá rô đồng kho nghệ", "category": "man", "tags": ["rainy_cold", "seafood", "comfort"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 1, "description": "Cá kho nghệ vàng thơm ấm bụng"},
    {"id": "dish_030", "name": "Gà xào sả ớt", "category": "man", "tags": ["rainy_cold", "quick", "meat"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 2, "description": "Gà xào sả ớt cay thơm kích thích vị giác"},
    {"id": "dish_031", "name": "Chả cá thác lác chiên thì là", "category": "man", "tags": ["all_weather", "kids_friendly", "seafood"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 0, "description": "Chả cá dai giòn thơm nức mùi thì là"},
    {"id": "dish_032", "name": "Đậu hũ chiên sả ớt (Chay)", "category": "man", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 15, "is_vegetarian": True, "spicy_level": 1, "description": "Đậu hũ vàng giòn áo lớp sả ớt thơm lừng"},

    # ==================== MÓN CANH (18 món) ====================
    {"id": "dish_033", "name": "Canh chua cá lóc", "category": "canh", "tags": ["hot_weather", "seafood", "comfort"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 0, "description": "Canh chua bông so đũa, bạc hà, cà chua thanh mát"},
    {"id": "dish_034", "name": "Canh rau ngót thịt bằm", "category": "canh", "tags": ["hot_weather", "quick", "kids_friendly", "meat"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 0, "description": "Canh rau ngót ngọt thanh nhẹ bụng"},
    {"id": "dish_035", "name": "Canh bí đỏ hầm xương", "category": "canh", "tags": ["all_weather", "kids_friendly", "meat", "comfort"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 0, "description": "Bí đỏ bùi ngọt bổ dưỡng cho cả nhà"},
    {"id": "dish_036", "name": "Canh cải bẹ xanh nấu gừng", "category": "canh", "tags": ["rainy_cold", "quick", "chay"], "prep_minutes": 15, "is_vegetarian": True, "spicy_level": 1, "description": "Canh cải ấm bụng thơm nhẹ vị gừng tươi"},
    {"id": "dish_037", "name": "Canh cua mồng tơi mướp hương", "category": "canh", "tags": ["hot_weather", "seafood", "comfort"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 0, "description": "Món canh giải nhiệt kinh điển mùa nắng nóng"},
    {"id": "dish_038", "name": "Canh khổ qua nhồi thịt", "category": "canh", "tags": ["hot_weather", "meat", "comfort"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 0, "description": "Khổ qua thanh mát hầm mềm cùng thịt bằm nấm mèo"},
    {"id": "dish_039", "name": "Canh rong biển đậu hũ non", "category": "canh", "tags": ["hot_weather", "quick", "kids_friendly", "chay"], "prep_minutes": 12, "is_vegetarian": True, "spicy_level": 0, "description": "Nhẹ nhàng, thanh đạm, nấu chỉ 10 phút"},
    {"id": "dish_040", "name": "Canh bí đao nấu tôm", "category": "canh", "tags": ["hot_weather", "quick", "seafood", "kids_friendly"], "prep_minutes": 18, "is_vegetarian": False, "spicy_level": 0, "description": "Bí đao mát lành ngọt vị tôm tươi"},
    {"id": "dish_041", "name": "Canh chua rau muống nấu me", "category": "canh", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 15, "is_vegetarian": True, "spicy_level": 0, "description": "Vị me chua dịu dễ ăn trong ngày oi bức"},
    {"id": "dish_042", "name": "Canh kim chi đậu hũ thịt heo", "category": "canh", "tags": ["rainy_cold", "quick", "meat", "comfort"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 2, "description": "Canh chua cay ấm nóng hợp ngày mưa"},
    {"id": "dish_043", "name": "Canh nấm hạt sen (Chay)", "category": "canh", "tags": ["all_weather", "chay", "kids_friendly", "comfort"], "prep_minutes": 25, "is_vegetarian": True, "spicy_level": 0, "description": "Nước dùng rau củ ngọt thanh cùng hạt sen bùi"},
    {"id": "dish_044", "name": "Canh sườn non nấu sấu / cà chua", "category": "canh", "tags": ["hot_weather", "meat"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 0, "description": "Canh sườn chua dịu kích thích ăn ngon"},
    {"id": "dish_045", "name": "Canh cà chua trứng (Canh mây)", "category": "canh", "tags": ["all_weather", "quick", "kids_friendly", "chay"], "prep_minutes": 10, "is_vegetarian": True, "spicy_level": 0, "description": "Nấu cực nhanh, màu sắc đẹp mắt"},
    {"id": "dish_046", "name": "Canh bầu nấu nghêu", "category": "canh", "tags": ["hot_weather", "quick", "seafood"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 0, "description": "Nghêu ngọt nước kết hợp bầu xanh thanh mát"},
    {"id": "dish_047", "name": "Canh khoai mỡ thịt bằm", "category": "canh", "tags": ["rainy_cold", "kids_friendly", "meat", "comfort"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 0, "description": "Canh khoai mỡ tím sánh dẻo thơm ngò gai"},
    {"id": "dish_048", "name": "Canh tần ô (cải cúc) thịt bằm", "category": "canh", "tags": ["rainy_cold", "quick", "meat"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 0, "description": "Rau cải cúc thơm dịu nấu thịt bằm"},
    {"id": "dish_049", "name": "Canh cải thảo cuộn thịt", "category": "canh", "tags": ["all_weather", "kids_friendly", "meat"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 0, "description": "Nước canh ngọt tự nhiên từ cải thảo và thịt"},
    {"id": "dish_050", "name": "Canh rau dền nấu tôm khô", "category": "canh", "tags": ["hot_weather", "quick", "seafood"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 0, "description": "Canh rau dền mát gan dễ ăn"},

    # ==================== MÓN XÀO / LUỘC / RAU (15 món) ====================
    {"id": "dish_051", "name": "Rau muống xào tỏi", "category": "xao", "tags": ["all_weather", "quick", "chay"], "prep_minutes": 10, "is_vegetarian": True, "spicy_level": 0, "description": "Rau muống giòn xanh thơm mùi tỏi phi"},
    {"id": "dish_052", "name": "Bông cải xanh xào tỏi / cà rốt", "category": "xao", "tags": ["all_weather", "quick", "kids_friendly", "chay"], "prep_minutes": 12, "is_vegetarian": True, "spicy_level": 0, "description": "Rau củ giòn ngọt giàu chất xơ"},
    {"id": "dish_053", "name": "Rau củ luộc chấm kho quẹt", "category": "xao", "tags": ["hot_weather", "comfort", "meat"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 1, "description": "Đậu bắp, bầu, cà rốt luộc chấm kho quẹt tóp mỡ"},
    {"id": "dish_054", "name": "Đậu que xào thịt bò", "category": "xao", "tags": ["all_weather", "quick", "meat"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 0, "description": "Đậu que giòn kết hợp bò mềm"},
    {"id": "dish_055", "name": "Cải thìa xào nấm đông cô", "category": "xao", "tags": ["all_weather", "quick", "chay"], "prep_minutes": 12, "is_vegetarian": True, "spicy_level": 0, "description": "Món rau thanh đạm bóng mượt dầu hào chay"},
    {"id": "dish_056", "name": "Su su xào trứng", "category": "xao", "tags": ["all_weather", "quick", "kids_friendly", "chay"], "prep_minutes": 15, "is_vegetarian": True, "spicy_level": 0, "description": "Su su thái sợi xào ngọt bùi cùng trứng"},
    {"id": "dish_057", "name": "Bắp cải luộc chấm trứng dầm mắm", "category": "xao", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 12, "is_vegetarian": True, "spicy_level": 0, "description": "Thanh mát, nhẹ bụng, chuẩn cơm nhà Bắc"},
    {"id": "dish_058", "name": "Giá hẹ xào đậu hũ", "category": "xao", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 10, "is_vegetarian": True, "spicy_level": 0, "description": "Nhanh gọn, thanh nhẹ cho ngày nắng"},
    {"id": "dish_059", "name": "Thiên lý xào thịt bò", "category": "xao", "tags": ["hot_weather", "quick", "meat"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 0, "description": "Hoa thiên lý giòn ngọt xào bò tái"},
    {"id": "dish_060", "name": "Khổ qua xào trứng", "category": "xao", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 15, "is_vegetarian": True, "spicy_level": 0, "description": "Khổ qua giòn thanh quyện trứng béo"},
    {"id": "dish_061", "name": "Đậu bắp luộc chấm chao", "category": "xao", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 10, "is_vegetarian": True, "spicy_level": 0, "description": "Đơn giản mà cực kỳ bắt cơm ngày chay"},
    {"id": "dish_062", "name": "Cà pháo dầm mắm tỏi ớt", "category": "xao", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 10, "is_vegetarian": True, "spicy_level": 1, "description": "Giòn tan ăn kèm canh cua hoặc thịt luộc"},
    {"id": "dish_063", "name": "Dưa cải chua xào tóp mỡ", "category": "xao", "tags": ["rainy_cold", "quick", "meat", "comfort"], "prep_minutes": 15, "is_vegetarian": False, "spicy_level": 1, "description": "Chua giòn đậm vị chống ngán ngày mưa"},
    {"id": "dish_064", "name": "Bí nụ xào tỏi", "category": "xao", "tags": ["all_weather", "quick", "kids_friendly", "chay"], "prep_minutes": 12, "is_vegetarian": True, "spicy_level": 0, "description": "Bí nụ non giòn ngọt dễ ăn"},
    {"id": "dish_065", "name": "Gỏi ngó sen tôm thịt", "category": "xao", "tags": ["hot_weather", "seafood", "meat"], "prep_minutes": 25, "is_vegetarian": False, "spicy_level": 1, "description": "Gỏi chua ngọt giòn sần sật giải ngấy"},

    # ==================== MÓN ĐƠN / MÓN NƯỚC (15 món) ====================
    {"id": "dish_066", "name": "Phở bò tái chín", "category": "don", "tags": ["rainy_cold", "broth", "meat", "comfort", "kids_friendly"], "prep_minutes": 45, "is_vegetarian": False, "spicy_level": 0, "description": "Nước dùng bò thơm hồi quế ấm nóng"},
    {"id": "dish_067", "name": "Bún riêu cua đồng", "category": "don", "tags": ["all_weather", "broth", "seafood", "comfort"], "prep_minutes": 40, "is_vegetarian": False, "spicy_level": 0, "description": "Nước dùng cà chua riêu cua đậm đà rau sống"},
    {"id": "dish_068", "name": "Bún thịt nướng chả giò", "category": "don", "tags": ["hot_weather", "meat", "kids_friendly"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 0, "description": "Món bún trộn mát mẻ đầy đủ rau dưa chua"},
    {"id": "dish_069", "name": "Cơm chiên dương châu", "category": "don", "tags": ["all_weather", "quick", "kids_friendly", "meat"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 0, "description": "Cơm chiên tơi hạt cùng lạp xưởng, tôm, đậu Hà Lan"},
    {"id": "dish_070", "name": "Hủ tiếu Nam Vang", "category": "don", "tags": ["all_weather", "broth", "meat", "seafood"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 0, "description": "Nước lèo xương ngọt thanh với tôm thịt trứng cút"},
    {"id": "dish_071", "name": "Bún bò Huế", "category": "don", "tags": ["rainy_cold", "broth", "meat", "comfort"], "prep_minutes": 50, "is_vegetarian": False, "spicy_level": 2, "description": "Đậm vị sả mắm ruốc nóng hổi ngày mưa"},
    {"id": "dish_072", "name": "Mì xào bò rau cải", "category": "don", "tags": ["all_weather", "quick", "meat", "kids_friendly"], "prep_minutes": 18, "is_vegetarian": False, "spicy_level": 0, "description": "Đổi gió bữa tối nhanh gọn đủ chất"},
    {"id": "dish_073", "name": "Cháo sườn quẩy nóng", "category": "don", "tags": ["rainy_cold", "broth", "kids_friendly", "meat", "comfort"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 0, "description": "Nhẹ bụng ấm người khi trời trở lạnh hoặc mệt"},
    {"id": "dish_074", "name": "Bún chả Hà Nội", "category": "don", "tags": ["hot_weather", "meat", "comfort"], "prep_minutes": 35, "is_vegetarian": False, "spicy_level": 0, "description": "Chả nướng thơm lừng chấm nước mắm đu đủ"},
    {"id": "dish_075", "name": "Bánh cuốn chả lụa", "category": "don", "tags": ["hot_weather", "quick", "meat", "kids_friendly"], "prep_minutes": 20, "is_vegetarian": False, "spicy_level": 0, "description": "Thanh nhẹ dễ ăn vào buổi trưa nắng"},
    {"id": "dish_076", "name": "Nui nấu xương hầm rau củ", "category": "don", "tags": ["all_weather", "broth", "kids_friendly", "meat"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 0, "description": "Món nước nhẹ nhàng rất hợp trẻ nhỏ"},
    {"id": "dish_077", "name": "Bún thái hải sản chua cay", "category": "don", "tags": ["rainy_cold", "broth", "seafood", "comfort"], "prep_minutes": 30, "is_vegetarian": False, "spicy_level": 2, "description": "Chua cay thơm lá chanh sả ấm bụng"},
    {"id": "dish_078", "name": "Bún xào chay thập cẩm (Chay)", "category": "don", "tags": ["hot_weather", "quick", "chay"], "prep_minutes": 20, "is_vegetarian": True, "spicy_level": 0, "description": "Bún gạo xào nấm, đậu hũ, cà rốt thanh đạm"},
    {"id": "dish_079", "name": "Phở chay nấm rau củ (Chay)", "category": "don", "tags": ["rainy_cold", "broth", "chay", "comfort"], "prep_minutes": 30, "is_vegetarian": True, "spicy_level": 0, "description": "Nước dùng củ cải lê táo thơm mùi hoa hồi"},
    {"id": "dish_080", "name": "Cơm tấm sườn bì chả", "category": "don", "tags": ["all_weather", "meat", "comfort"], "prep_minutes": 40, "is_vegetarian": False, "spicy_level": 0, "description": "Đĩa cơm tấm đủ vị cho bữa cuối tuần cả nhà"},
]
