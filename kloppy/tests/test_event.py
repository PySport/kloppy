import pytest

from kloppy import statsbomb
from kloppy.domain import EventDataset, FilteredDataset


def minutes_played(dataset):
    return {
        row.player.player_id: row.duration
        for row in dataset.aggregate("minutes_played")
    }


class TestEvent:
    """"""

    @pytest.fixture
    def event_data(self, base_dir) -> str:
        return base_dir / "files/statsbomb_event.json"

    @pytest.fixture
    def lineup_data(self, base_dir) -> str:
        return base_dir / "files/statsbomb_lineup.json"

    @pytest.fixture()
    def dataset(self, lineup_data: str, event_data: str) -> EventDataset:
        return statsbomb.load(
            lineup_data=lineup_data,
            event_data=event_data,
            coordinates="statsbomb",
        )

    def test_navigation(self, dataset: EventDataset):
        """
        Test navigating (next/prev) through events
        """
        passes = dataset.find_all("pass")
        assert passes[0].next("pass") == passes[1]
        assert passes[1].prev("pass") == passes[0]
        assert passes[0].next() == dataset.get_event_by_id(
            "61da36dc-d862-416c-8ee3-1a0cd24dc086"
        )

        goals = dataset.find_all("shot.goal")
        assert len(goals) == 3
        assert goals[0].prev("shot.goal") is None
        assert goals[0].next("shot.goal") == goals[1]
        assert goals[0].next("shot.goal") == goals[2].prev("shot.goal")
        assert goals[2].next("shot.goal") is None

        first_goal = dataset.find("shot.goal")
        assert first_goal == goals[0]
        assert first_goal.next(".goal") == goals[1]
        assert first_goal.next(".goal").next(".goal") == goals[2]
        assert first_goal.next(".goal").next(".goal").next(".goal") is None

    def test_filter(self, dataset: EventDataset):
        """
        Test filtering allows simple 'css selector' (<event_type>.<result>)
        """
        # Perform the filter
        goals_dataset = dataset.filter("shot.goal")

        # Assert data correctness
        df = goals_dataset.to_df(engine="pandas")
        assert df["event_id"].to_list() == [
            "4c7c4ab1-6b9f-4504-a237-249c2e0c549f",
            "683c6752-13bc-4892-94ed-22e1c938f1f7",
            "55d71847-9511-4417-aea9-6f415e279011",
        ]

        # Assert type correctness
        assert isinstance(goals_dataset, FilteredDataset)
        assert isinstance(goals_dataset, EventDataset)
        assert type(goals_dataset).__name__ == "FilteredEventDataset"

        # Filtering again should not break the class structure
        subset = goals_dataset.filter(lambda x: True)
        assert type(subset).__name__ == "FilteredEventDataset"

    def test_filter_does_not_change_source_player_timelines(
        self, dataset: EventDataset
    ):
        before = minutes_played(dataset)

        dataset.filter("pass")

        assert minutes_played(dataset) == before

    def test_transforming_filtered_dataset_does_not_change_source_minutes_played(
        self, dataset: EventDataset
    ):
        before = minutes_played(dataset)

        dataset.filter("pass").transform(to_coordinate_system="kloppy")

        assert minutes_played(dataset) == before

    def test_transform_filtered_events_preserves_context(
        self, dataset: EventDataset
    ):
        pass_id = "34208ade-2af4-45c3-970e-655937cad938"
        receipt_id = "61da36dc-d862-416c-8ee3-1a0cd24dc086"
        original_coordinates = [event.coordinates for event in dataset]
        original_coordinate_system = dataset.metadata.coordinate_system
        passes = dataset.filter("pass")

        transformed = passes.transform(to_coordinate_system="opta")
        expected = dataset.transform(to_coordinate_system="opta")
        transformed_pass = transformed.get_event_by_id(pass_id)
        receipt = transformed_pass.next()

        assert isinstance(transformed, FilteredDataset)
        assert [event.event_id for event in transformed] == [
            event.event_id for event in passes
        ]
        assert [event.coordinates for event in transformed] == [
            event.coordinates for event in expected.filter("pass")
        ]
        assert transformed.get_event_by_id(receipt_id) is None
        assert receipt.event_id == receipt_id
        assert (
            receipt.coordinates
            == expected.get_event_by_id(receipt_id).coordinates
        )
        assert (
            receipt.coordinates
            != dataset.get_event_by_id(receipt_id).coordinates
        )
        assert receipt.prev() is transformed_pass
        assert receipt.dataset is transformed_pass.dataset
        assert (
            receipt.dataset.metadata.coordinate_system
            == expected.metadata.coordinate_system
        )
        related_events = transformed_pass.get_related_events()
        assert len(related_events) == 1
        assert related_events[0] is receipt

        source_pass = dataset.get_event_by_id(pass_id)
        source_receipt = dataset.get_event_by_id(receipt_id)
        assert source_pass.next() is source_receipt
        assert source_pass.get_related_events()[0] is source_receipt
        assert all(event.dataset is dataset for event in dataset)
        assert [event.coordinates for event in dataset] == original_coordinates
        assert dataset.metadata.coordinate_system is original_coordinate_system

    def test_export_transformed_filtered_events_can_access_related_events(
        self, dataset: EventDataset
    ):
        passes = dataset.filter("pass").transform(to_coordinate_system="opta")

        df = passes.to_df(
            "event_id",
            related_count=lambda event: len(event.get_related_events()),
            engine="pandas",
        )

        assert df["event_id"].tolist() == [event.event_id for event in passes]
        assert (
            df.set_index("event_id").loc[
                "34208ade-2af4-45c3-970e-655937cad938", "related_count"
            ]
            == 1
        )

    def test_map(self, dataset: EventDataset):
        """
        Test the `map` method on a Dataset to allow chaining (filter and map)
        """
        goals_dataset = dataset.filter("shot.goal")

        assert goals_dataset.records[0].player is not None
        goals_dataset = goals_dataset.map(
            lambda event: event.replace(player=None)
        )

        assert [record.player for record in goals_dataset] == [
            None,
            None,
            None,
        ]

    def test_find_all(self, dataset: EventDataset):
        """
        Test find_all allows simple 'css selector' (<event_type>.<result>)
        """
        goals = dataset.find_all("shot.goal")
        assert len(goals) == 3
        assert goals[0].prev("shot.goal") is None
        assert goals[0].next("shot.goal") == goals[1]
        assert goals[0].next("shot.goal") == goals[2].prev("shot.goal")
        assert goals[2].next("shot.goal") is None
