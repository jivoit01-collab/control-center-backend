from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0002_sapinventoryagingsnapshot_sapinventorymovement_and_more"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="sapcompany",
            name="service_layer_ok",
        ),
    ]
