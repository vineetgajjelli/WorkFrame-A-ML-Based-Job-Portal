from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("portal", "0001_initial")]
    operations = [
        migrations.AddIndex(
            model_name="job",
            index=GinIndex(
                SearchVector("title", weight="A", config="english") +
                SearchVector("description", weight="C", config="english"),
                name="portal_job_search_gin",
            ),
        )
    ]
