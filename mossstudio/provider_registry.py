from __future__ import annotations

from threading import RLock

from mossstudio.provider_contracts import ProviderDescriptor, ProviderStatus, RuntimeProvider


class ProviderRegistryError(ValueError):
    pass


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, RuntimeProvider] = {}
        self._descriptors: dict[str, ProviderDescriptor] = {}
        self._lock = RLock()

    def register(self, provider: RuntimeProvider) -> None:
        descriptor = provider.descriptor
        if descriptor.status is not ProviderStatus.OPERATIONAL:
            raise ProviderRegistryError(
                f"Only implemented providers can be registered as operational: {descriptor.provider_id}"
            )
        self._register_descriptor(descriptor, provider)

    def register_placeholder(self, descriptor: ProviderDescriptor) -> None:
        if descriptor.status is not ProviderStatus.PLACEHOLDER:
            raise ProviderRegistryError("Placeholder registrations must use the placeholder status.")
        self._register_descriptor(descriptor, None)

    def _register_descriptor(
        self,
        descriptor: ProviderDescriptor,
        provider: RuntimeProvider | None,
    ) -> None:
        if not descriptor.provider_id.strip() or not descriptor.protocol_version.strip():
            raise ProviderRegistryError("Provider ID and protocol version are required.")
        with self._lock:
            if descriptor.provider_id in self._descriptors:
                raise ProviderRegistryError(f"Provider is already registered: {descriptor.provider_id}")
            self._descriptors[descriptor.provider_id] = descriptor
            if provider is not None:
                self._providers[descriptor.provider_id] = provider

    def descriptor(self, provider_id: str) -> ProviderDescriptor:
        with self._lock:
            try:
                return self._descriptors[provider_id]
            except KeyError as exc:
                raise ProviderRegistryError(f"Unknown provider: {provider_id}") from exc

    def get(self, provider_id: str) -> RuntimeProvider:
        with self._lock:
            descriptor = self.descriptor(provider_id)
            provider = self._providers.get(provider_id)
            if provider is None or descriptor.status is not ProviderStatus.OPERATIONAL:
                raise ProviderRegistryError(f"Provider is registered as a placeholder, not operational: {provider_id}")
            return provider

    def descriptors(self) -> tuple[ProviderDescriptor, ...]:
        with self._lock:
            return tuple(self._descriptors.values())


def register_future_provider_placeholders(registry: ProviderRegistry) -> None:
    definitions = (
        ("ideogram4.6", "Ideogram 4.6", ("image",), ("text-to-image", "image-edit")),
        ("wangp", "WanGP", ("image", "video", "audio", "3d"), ("generation", "editing")),
        ("comfyui", "ComfyUI", ("image", "video", "audio", "3d"), ("workflow",)),
        ("diffusers", "Hugging Face Diffusers", ("image", "video", "audio"), ("pipeline",)),
    )
    for provider_id, display_name, modalities, tasks in definitions:
        if any(item.provider_id == provider_id for item in registry.descriptors()):
            continue
        registry.register_placeholder(
            ProviderDescriptor(
                provider_id=provider_id,
                display_name=display_name,
                protocol_version="1",
                modalities=modalities,
                tasks=tasks,
                status=ProviderStatus.PLACEHOLDER,
                description="Registration only; runtime integration and execution are not implemented.",
            )
        )
