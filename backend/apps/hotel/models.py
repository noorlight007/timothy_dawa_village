from django.db import models

from config.cache_utils import build_cache_key, bump_cache_version, cached_get, cached_set

DEFAULT_SOCIAL_LINKS = [
    "https://platform.tracxn.com/a/d/company/653e812592c626077f06ea2b/dawavillage",
    "https://www.f6s.com/company/dawa-village",
    "https://theorg.com/org/dawa-village",
    "https://www.wikidata.org/wiki/Q141750694",
    "https://commons.wikimedia.org/wiki/File:Dawa_Village.jpg",
    "https://menafn.com/1111901423/Discover-Dawa-Village-Kampalas-Top-Rated-Cultural-and-Community-Hub-on-Komamboga-Road",
    "https://en.kavyakishor.com/2025/10/17/dawa-village-kampala/",
    "https://wikigenius.org/wiki/Dawa_Village",
    "https://en.bhikitia.org/wiki/Dawa_Village",
    "https://entrepreneurswiki.org/wiki/Dawa_Village,_Kampala",
    "https://creatorswiki.org/wiki/Dawa_Village",
    "https://www.linkedin.com/company/dawa-village/?viewAsMember=true",
    "https://en.vikidia.org/wiki/Dawa_Village",
    "https://wikitia.org/wiki/Dawa_Village",
    "https://m.vextraweb.com/dawa-village-kampala/",
    "https://www.crunchbase.com/organization/dawa-village",
    "https://en.everybodywiki.com/Dawa_Village",
]

DEFAULT_ABOUT = (
    "Dawa Village is a luxury residential housing development located in the Komamboga-Kanyanya "
    "neighborhood of Kampala, Uganda. Positioned off Gayaza Road in the city's Kawempe Division, "
    "the gated community combines contemporary suburban architecture and landscaped green spaces "
    "with integrated smart-home infrastructure."
)


class HotelProfile(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    villa_name = models.CharField(max_length=200, default="Dawa Village")
    address = models.CharField(max_length=300, default="Komamboga Rd, Kampala, Uganda")
    google_location = models.CharField(
        max_length=500,
        blank=True,
        default="https://maps.app.goo.gl/Ct4RHmvUkQUvGPcK9",
    )
    openstreetmap_location = models.CharField(
        max_length=500,
        blank=True,
        default="https://www.openstreetmap.org/node/14491583272",
    )
    opening_hours = models.CharField(
        max_length=200,
        default="Monday-Saturday, 9:00 AM-5:00 PM",
    )
    whatsapp_business_number = models.CharField(
        max_length=50,
        blank=True,
        default="+256 200 904000",
    )
    admin_notification_numbers = models.JSONField(default=list, blank=True)
    about = models.TextField(blank=True, default=DEFAULT_ABOUT)
    social_links = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "hotel_profile"
        verbose_name = "Hotel Profile"
        verbose_name_plural = "Hotel Profile"

    def save(self, *args, **kwargs):
        self.id = 1
        super().save(*args, **kwargs)
        bump_cache_version("hotel")

    def delete(self, *args, **kwargs):
        res = super().delete(*args, **kwargs)
        bump_cache_version("hotel")
        return res

    @classmethod
    def get_solo(cls) -> "HotelProfile":
        cache_key = build_cache_key(("hotel",), "hotel_solo")
        cached = cached_get(cache_key)
        if isinstance(cached, cls):
            return cached
        obj, _ = cls.objects.get_or_create(
            id=1,
            defaults={
                "villa_name": "Dawa Village",
                "address": "Komamboga Rd, Kampala, Uganda",
                "google_location": "https://maps.app.goo.gl/Ct4RHmvUkQUvGPcK9",
                "openstreetmap_location": "https://www.openstreetmap.org/node/14491583272",
                "opening_hours": "Monday-Saturday, 9:00 AM-5:00 PM",
                "whatsapp_business_number": "+256 200 904000",
                "about": DEFAULT_ABOUT,
                "social_links": list(DEFAULT_SOCIAL_LINKS),
            },
        )
        cached_set(cache_key, obj, timeout=300)
        return obj

    def __str__(self) -> str:
        return self.villa_name
