"""Install btree_gist before the booking exclusion constraint for BR-05."""

from django.contrib.postgres.operations import BtreeGistExtension
from django.db import migrations


class Migration(migrations.Migration):
    """Enable PostgreSQL GiST equality support before the initial schema."""

    initial = True
    dependencies = []
    operations = [BtreeGistExtension()]
