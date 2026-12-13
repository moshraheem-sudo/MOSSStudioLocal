import unittest

from mossstudio.downloads import MODEL_FILES
from mossstudio.model_catalog import (
    FILTER_EDIT,
    FILTER_IMAGE,
    FILTER_VIDEO,
    TASK_IMAGE_TO_VIDEO,
    TASK_TEXT_TO_IMAGE,
    TASK_UPSCALE,
    adapter_for_component,
    definition,
    model_definitions,
    models_for_filter,
    models_for_task,
)


class ModelCatalogTests(unittest.TestCase):
    def test_every_component_key_exists_in_download_catalog(self):
        keys = {spec.key for spec in MODEL_FILES}
        for item in model_definitions():
            if item.engine == "ideogram":
                self.assertEqual(item.components, ())
                continue
            for key in item.component_keys:
                self.assertIn(key, keys, f"{item.model_id} refers to missing component {key}")

    def test_every_model_has_a_category(self):
        for item in model_definitions():
            if item.model_id == "translator_ar_en":
                continue
            self.assertTrue(item.tasks, f"{item.model_id} has no task category")

    def test_video_models_are_exposed_for_video_generation(self):
        video = models_for_filter(FILTER_VIDEO)
        self.assertIn("wan22_i2v", {item.model_id for item in video})
        self.assertIn("wan22_i2v", {item.model_id for item in models_for_task(TASK_IMAGE_TO_VIDEO)})

    def test_image_and_edit_windows_show_usable_models(self):
        image_ids = {item.model_id for item in models_for_filter(FILTER_IMAGE)}
        edit_ids = {item.model_id for item in models_for_filter(FILTER_EDIT)}
        self.assertIn("moss", image_ids)
        self.assertIn("qwen_edit", edit_ids)
        self.assertNotIn("qwen_edit", image_ids)
        self.assertNotIn("wan22_i2v", image_ids)

    def test_upscaler_is_classified(self):
        ids = {item.model_id for item in models_for_task(TASK_UPSCALE)}
        self.assertEqual(ids, {"upscaler"})

    def test_adapters_have_an_existing_base_model(self):
        for key in ("alt_lora", "original_lora", "wan22_i2v_lora_high", "p_h3_lora"):
            adapter = adapter_for_component(key)
            self.assertIsNotNone(adapter)
            self.assertIsNotNone(definition(adapter.base_model))

    def test_image_to_image_models_are_listed_as_edit_capable(self):
        edit_ids = {item.model_id for item in models_for_filter(FILTER_EDIT)}
        for model_id in ("moss", "flux2_klein", "qwen_turbo", "qwen_edit"):
            self.assertIn(model_id, edit_ids)

    def test_text_to_image_definition_is_present(self):
        self.assertTrue(models_for_task(TASK_TEXT_TO_IMAGE))


if __name__ == "__main__":
    unittest.main()
