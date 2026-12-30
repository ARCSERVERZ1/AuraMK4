from django.db import models

# Create your models here.


class HomeAutomation(models.Model):
    uid = models.AutoField(primary_key=True)
    user = models.CharField(
        max_length=100,
        default=""
    )
    House = models.CharField(max_length=120)
    room = models.CharField(max_length=100)
    device_name = models.CharField(max_length=100)
    action = models.CharField(max_length=100)
    api_url = models.TextField()
    display_order = models.PositiveIntegerField(default=1)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "home_automation"
        ordering = ["room", "device_name", "display_order"]
        unique_together = ("room", "device_name", "action")

    def __str__(self):
        return f"{self.room} - {self.device_name} - {self.action}"

class UserHouseMapping(models.Model):

    user = models.CharField(max_length=100)
    house = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "house")



class LocationLog(models.Model):


    uid = models.AutoField(primary_key=True)
    user = models.CharField(max_length=200)
    timestamp = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    visibility = models.IntegerField()
    place_name = models.CharField(max_length=200)
    remarks = models.TextField(blank=True)
    status = models.CharField()
    latitude = models.CharField(max_length=200)
    longitude = models.CharField(max_length=200)
    map_url = models.URLField(blank=True)
    class Meta:
        db_table = "location_log"
        ordering = ["-timestamp"]

    def __str__(self):
        return self.place_name


from django.db import models


class DeviceTelemetry(models.Model):
    username = models.CharField(max_length=150)
    device_model = models.CharField(max_length=100)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    is_charging = models.BooleanField(default=False)
    battery_level = models.IntegerField(null=True, blank=True)
    signal_strength = models.IntegerField(null=True, blank=True)
    network_type = models.CharField(max_length=50, blank=True, null=True)
    os_version = models.CharField(max_length=50, blank=True, null=True)
    locale = models.CharField(max_length=20, blank=True, null=True)
    uptime_ms = models.BigIntegerField(null=True, blank=True)
    screen_brightness = models.IntegerField(null=True, blank=True)
    sos_flag = models.BooleanField(default=False)
    Remarks = models.CharField(max_length=250, blank=True, null=True)
    status = models.IntegerField(default=1)

    # Timestamps
    timestamp = models.DateTimeField()  # Sent from the Android app
    logged_at = models.DateTimeField(auto_now_add=True)  # Logged automatically by Django server time

    def __str__(self):
        return f"{self.username} - {self.device_model} (SOS: {self.sos_flag})"

class LatchedPage(models.Model):
    html_content = models.TextField(blank=True, default="")
    is_latched = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_slot(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
class SavedLatch(models.Model):
    name = models.CharField(max_length=120)
    html_content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.name