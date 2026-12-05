"""Zomato, backed by synthetic fixture data (data/fixtures/zomato.json)."""

from bestcart.adapters.fixture import FixtureAdapter


class Zomato(FixtureAdapter):
    name = "Zomato"
