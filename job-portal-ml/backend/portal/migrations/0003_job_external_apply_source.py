from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("portal", "0002_job_search_index")]

    operations = [
        migrations.AddField(
            model_name="job",
            name="external_apply_url",
            field=models.URLField(blank=True),
        ),
        migrations.AddField(
            model_name="job",
            name="source_checked_on",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="job",
            name="work_mode",
            field=models.CharField(
                choices=[
                    ("remote", "Remote"),
                    ("hybrid", "Hybrid"),
                    ("on-site", "On-Site"),
                    ("not specified", "Not Specified"),
                ],
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="job",
            name="employment_type",
            field=models.CharField(
                choices=[
                    ("full-time", "Full-Time"),
                    ("part-time", "Part-Time"),
                    ("contract", "Contract"),
                    ("internship", "Internship"),
                    ("not specified", "Not Specified"),
                ],
                max_length=20,
            ),
        ),
    ]
