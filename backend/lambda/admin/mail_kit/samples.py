"""Every catalogue message, rendered with fictional data."""

from __future__ import annotations

from mail_kit.samples_common import Sample
from mail_kit.samples_customer import customer_samples
from mail_kit.samples_internal import internal_samples

SAMPLES: list[Sample] = internal_samples() + customer_samples()
CATALOGUE_IDS = frozenset(sample.message.catalogue_id for sample in SAMPLES if sample.snapshot)
