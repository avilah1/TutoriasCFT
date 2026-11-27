from django.db import migrations


def preparar_agenda(apps, schema_editor):
    control = apps.get_model("catalogo", "ControlAgenda")
    control.objects.using(schema_editor.connection.alias).get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0002_initial")]
    operations = [migrations.RunPython(preparar_agenda, migrations.RunPython.noop)]
