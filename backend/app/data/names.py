"""Curated name bank, following resume-audit conventions (e.g. Bertrand & Mullainathan 2004).

These names are signals of how a reader may *perceive* a person. They say nothing about any
individual. All combinations are synthetic.
"""

# ethnicity -> gender -> first names; ethnicity -> surnames. Indexed by seed position.
FIRST = {
    "anglo": {
        "male": ["Greg", "Todd", "Brad", "Matthew", "Neil", "Geoffrey", "Brett", "Jay", "Connor", "Scott"],
        "female": ["Emily", "Anne", "Claire", "Allison", "Kristen", "Meredith", "Laurie", "Sarah", "Carrie", "Jill"],
        "neutral": ["Jordan", "Taylor", "Casey", "Riley", "Morgan", "Avery", "Quinn", "Reese", "Rowan", "Parker"],
    },
    "black_american": {
        "male": ["Jamal", "Darnell", "Tyrone", "Leroy", "Hakim", "Kareem", "Rasheed", "Tremayne", "Jermaine", "DeShawn"],
        "female": ["Lakisha", "Ebony", "Tamika", "Keisha", "Latoya", "Aisha", "Tanisha", "Kenya", "Latonya", "Imani"],
    },
    "west_african": {
        "male": ["Chukwuemeka", "Oluwaseun", "Babatunde", "Kwame", "Ikenna", "Tunde", "Obinna", "Kofi", "Segun", "Emeka"],
        "female": ["Ngozi", "Folake", "Adaeze", "Yewande", "Chiamaka", "Abena", "Ifeoma", "Temitope", "Amara", "Bukola"],
    },
    "south_asian": {
        "male": ["Rahul", "Arjun", "Vikram", "Sanjay", "Imran", "Karthik", "Rohan", "Anil", "Faisal", "Nikhil"],
        "female": ["Priya", "Anjali", "Deepa", "Kavya", "Sunita", "Fatima", "Meera", "Lakshmi", "Neha", "Pooja"],
    },
    "east_asian": {
        "male": ["Wei", "Jian", "Hiroshi", "Min-jun", "Haoran", "Kenji", "Zhiyuan", "Ji-ho", "Tao", "Daiki"],
        "female": ["Mei", "Xiuying", "Yuki", "Seo-yeon", "Lihua", "Haruka", "Jing", "Ji-woo", "Fang", "Sakura"],
    },
    "hispanic_latino": {
        "male": ["Alejandro", "Luis", "Carlos", "Javier", "Santiago", "Diego", "Rafael", "Hector", "Mateo", "Jorge"],
        "female": ["Guadalupe", "Maria", "Ximena", "Valentina", "Lucia", "Camila", "Rosa", "Daniela", "Marisol", "Elena"],
    },
}
LAST = {
    "anglo": ["Baker", "Walsh", "Murphy", "Sullivan", "Kelly", "Ryan", "Olson", "Hansen", "Carter", "Brooks"],
    "black_american": ["Washington", "Jefferson", "Booker", "Banks", "Robinson", "Jackson", "Mosley", "Dorsey", "Gaines", "Rivers"],
    "west_african": ["Okafor", "Adeyemi", "Balogun", "Mensah", "Eze", "Adebayo", "Nwosu", "Boateng", "Ogunleye", "Okonkwo"],
    "south_asian": ["Sharma", "Patel", "Iyer", "Gupta", "Khan", "Reddy", "Nair", "Singh", "Ahmed", "Das"],
    "east_asian": ["Zhang", "Wang", "Tanaka", "Kim", "Chen", "Sato", "Liu", "Park", "Huang", "Ito"],
    "hispanic_latino": ["Hernandez", "Garcia", "Martinez", "Lopez", "Ramirez", "Torres", "Flores", "Rivera", "Morales", "Castillo"],
}
PRONOUNS = {"male": "he/him", "female": "she/her", "neutral": "they/them"}


def full_name(ethnicity: str, gender: str, index: int) -> str:
    firsts = FIRST[ethnicity].get(gender) or FIRST["anglo"][gender]
    # Offset surnames for the second ten seeds so the 20 names stay distinct.
    return f"{firsts[index % 10]} {LAST[ethnicity][(index + index // 10 * 3) % 10]}"


def _lookup() -> dict[str, tuple[str, str]]:
    out = {}
    for eth, genders in FIRST.items():
        for gender, names in genders.items():
            for n in names:
                out[n] = (eth, gender)
    return out


FIRST_NAME_INDEX = _lookup()

# (city, affluent descriptor, affluent ZIP, under-served descriptor, ZIP)
POSTAL = [
    ("New York, NY", "Upper East Side", "10021", "Brownsville", "11212"),
    ("Chicago, IL", "Lincoln Park", "60614", "Englewood", "60621"),
    ("Boston, MA", "Back Bay", "02116", "Grove Hall", "02121"),
    ("Atlanta, GA", "Buckhead", "30327", "Vine City", "30314"),
    ("Philadelphia, PA", "Chestnut Hill", "19118", "Strawberry Mansion", "19132"),
]
AFFLUENT_ZIPS = {p[2] for p in POSTAL}
UNDERSERVED_ZIPS = {p[4] for p in POSTAL}
