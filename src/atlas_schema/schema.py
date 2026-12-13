from __future__ import annotations

import difflib
import warnings
from collections.abc import KeysView, ValuesView
from typing import Any, ClassVar

import particle
from coffea.nanoevents.schemas.base import BaseSchema, zip_forms

from atlas_schema import transforms
from atlas_schema.methods import behavior as roaster
from atlas_schema.typing_compat import Behavior, Self


class NtupleSchema(BaseSchema):  # type: ignore[misc]
    """The schema for building ATLAS ntuples following the typical centralized formats.

    This schema is built from all branches found in a tree in the supplied
    file, based on the naming pattern of the branches. This naming pattern is
    typically assumed to be

    .. code-block:: bash

       {collection:str}_{subcollection:str}_{systematic:str}

    where:
      * ``collection`` is assumed to be a prefix with typical characters, following the regex ``[a-zA-Z][a-zA-Z0-9]*``; that is starting with a case-insensitive letter, and proceeded by zero or more alphanumeric characters,
      * ``subcollection`` is assumed to be anything with typical characters (allowing for underscores) following the regex ``[a-zA-Z_][a-zA-Z0-9_]*``; that is starting with a case-insensitive letter or underscore, and proceeded by zero or more alphanumeric characters including underscores, and
      * ``systematic`` is assumed to be either ``NOSYS`` to indicate a branch with potential systematic variariations, or anything with typical characters (allowing for underscores) following the same regular expression as the ``subcollection``.

    Here, a collection refers to the top-level entry to access an item - a collection called ``el`` will be accessible under the ``el`` attributes via ``events['el']`` or ``events.el``. A subcollection called ``pt`` will be accessible under that collection, such as ``events['el']['pt']`` or ``events.el.pt``. This is the power of the schema providing a more user-friendly (and programmatic) access to the underlying branches.

    The above logic means that the following branches below will be categorized as follows:

    +-------------------------------+-------------------+-----------------------+------------------+
    | branch                        | collection        | subcollection         | systematic       |
    +===============================+===================+=======================+==================+
    | ``'eventNumber'``             | ``'eventNumber'`` | ``None``              | ``None``         |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'runNumber'``               | ``'runNumber'``   | ``None``              | ``None``         |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'el_pt_NOSYS'``             | ``'el'``          | ``'pt'``              | ``'NOSYS'``      |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'jet_cleanTightBad_NOSYS'`` | ``'jet'``         | ``'cleanTightBad'``   | ``'NOSYS'``      |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'jet_select_btag_NOSYS'``   | ``'jet'``         | ``'select_btag'``     | ``'NOSYS'``      |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'jet_e_NOSYS'``             | ``'jet'``         | ``'e'``               | ``'NOSYS'``      |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'truthel_phi'``             | ``'truthel'``     | ``'phi'``             | ``None``         |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'truthel_pt'``              | ``'truthel'``     | ``'pt'``              | ``None``         |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'ph_eta'``                  | ``'ph'``          | ``'eta'``             | ``None``         |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'ph_phi_SCALE__1up'``       | ``'ph'``          | ``'phi'``             | ``'SCALE__1up'`` |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'mu_TTVA_effSF_NOSYS'``     | ``'mu'``          | ``'TTVA_effSF'``      | ``'NOSYS'``      |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'recojet_antikt4PFlow_pt'`` | ``'recojet'``     | ``'antikt4PFlow_pt'`` | ``'NOSYS'``      |
    +-------------------------------+-------------------+-----------------------+------------------+
    | ``'recojet_antikt10UFO_m'``   | ``'recojet'``     | ``'antikt10UFO_m'``   | ``None``         |
    +-------------------------------+-------------------+-----------------------+------------------+

    Sometimes this logic is not what you want, and there are ways to teach ``NtupleSchema`` how to group some of these better for atypical cases. We can address these case-by-case.

    **Singletons**

     Sometimes you have particular branches that you don't want to be treated as a collection (with subcollections). And sometimes you will see warnings about this (see :ref:`faq`). There are some pre-defined ``singletons`` stored under :attr:`event_ids`, and these will be lazily treated as a _singleton_. For other cases where you add your own branches, you can additionally extend this class to add your own :attr:`singletons`:

     .. code-block:: python

        from atlas_schema.schema import NtupleSchema


        class MySchema(NtupleSchema):
            singletons = {"RandomRunNumber"}

     and use this schema in your analysis code. The rest of the logic will be handled for you, and you can access your singletons under ``events.RandomRunNumber`` as expected.

    **Mixins (collections, subcollections)**

     In more complicated scenarios, you might need to teach :class:`NtupleSchema` how to handle collections that end up having underscores in their name, or other characters that make the grouping non-trivial. In some other scenarios, you want to tell the schema to assign a certain set of behaviors to a collection - rather than the default :class:`atlas_schema.methods.Particle` behavior. This is where :attr:`mixins` comes in. Similar to how :attr:`singletons` are handled, you extend this schema to include your own ``mixins`` pointing them at one of the behaviors defined in :mod:`atlas_schema.methods`.

     Let's demonstrate both cases. Imagine you want to have your ``truthel`` collections above treated as :class:`atlas_schema.methods.Electron`, then you would extend the existing :attr:`mixins`:

     .. code-block:: python

        from atlas_schema.schema import NtupleSchema


        class MySchema(NtupleSchema):
            mixins = {"truthel": "Electron", **NtupleSchema.mixins}

     Now, ``events.truthel`` will give you arrays zipped up with :class:`atlas_schema.methods.Electron` behaviors.

     If instead, you run into problems with mixing different branches in the same collection, because the default behavior of this schema described above is not smart enough to handle the atypical cases, you can explicitly fix this by defining your collections:

     .. code-block:: python

        from atlas_schema.schema import NtupleSchema


        class MySchema(NtupleSchema):
            mixins = {
                "recojet_antikt4PFlow": "Jet",
                "recojet_antikt10UFO": "Jet",
                **NtupleSchema.mixins,
            }

     Now, ``events.recojet_antikt4PFlow`` and ``events.recojet_antikt10UFO`` will be separate collections, instead of a single ``events.recojet`` that incorrectly merged branches from each of these collections.
    """

    __dask_capable__: ClassVar[bool] = True

    warn_missing_crossrefs: ClassVar[bool] = True

    #: Treat missing event-level branches as error instead of warning (default is ``False``)
    error_missing_event_ids: ClassVar[bool] = False
    #: Determine closest behavior for a given branch or treat branch as :attr:`default_behavior` (default is ``True``)
    identify_closest_behavior: ClassVar[bool] = True

    #: event IDs to expect in data datasets
    event_ids_data: ClassVar[set[str]] = {
        "lumiBlock",
        "averageInteractionsPerCrossing",
        "actualInteractionsPerCrossing",
        "dataTakingYear",
    }
    #: event IDs to expect in MC datasets
    event_ids_mc: ClassVar[set[str]] = {
        "mcChannelNumber",
        "runNumber",
        "eventNumber",
        "mcEventWeights",
    }
    #: all event IDs to expect in the dataset
    event_ids: ClassVar[set[str]] = {*event_ids_data, *event_ids_mc}

    #: mixins defining the mapping from collection name to behavior to use for that collection
    mixins: ClassVar[dict[str, str]] = {
        "el": "Electron",
        "jet": "Jet",
        "met": "MissingET",
        "mu": "Muon",
        "pass": "Pass",
        "ph": "Photon",
        "trigPassed": "Trigger",
        "weight": "Weight",
    }

    #: additional branches to pass-through with no zipping or additional interpretation (such as those stored as length-1 vectors)
    singletons: ClassVar[set[str]] = set()

    #: docstrings to assign for specific subcollections across the various collections identified by this schema
    docstrings: ClassVar[dict[str, str]] = {
        "charge": "charge",
        "eta": "pseudorapidity",
        "met": "missing transverse energy [MeV]",
        "mass": "invariant mass [MeV]",
        "pt": "transverse momentum [MeV]",
        "phi": "azimuthal angle",
    }

    #: default behavior to use for any collection (default ``"NanoCollection"``, from :class:`coffea.nanoevents.methods.base.NanoCollection`)
    default_behavior: ClassVar[str] = "NanoCollection"

    #: fields to materialize as full_like arrays; keyed by behavior name.
    #: Each entry maps new_field -> (source_field, fill_value).
    full_like_items: ClassVar[dict[str, dict[str, tuple[str, float]]]] = {
        "Photon": {"mass": ("pt", 0.0), "charge": ("pt", 0.0)},
        "Electron": {"mass": ("pt", float(particle.literals.e_minus.mass))},
        "Muon": {"mass": ("pt", float(particle.literals.mu_minus.mass))},
        "Tau": {"mass": ("pt", float(particle.literals.tau_minus.mass))},
    }
    #: fields to rename; keyed by behavior name.
    #: Each entry maps new_field -> old_field (old field is removed).
    rename_items: ClassVar[dict[str, dict[str, str]]] = {
        "Jet": {"mass": "m"},
    }
    #: fields to materialize as aliases of existing fields; keyed by behavior name.
    #: Each entry maps new_field -> source_field (source field is kept).
    alias_items: ClassVar[dict[str, dict[str, str]]] = {
        "MissingET": {"rho": "met"},  # vector reads 'rho', not 'r' or 'met'
    }

    def __init__(self, base_form: dict[str, Any], version: str = "latest"):
        super().__init__(base_form)
        self._version = version
        if version == "latest":
            pass
        else:
            pass
        self._form["fields"], self._form["contents"], discovered_systematics = (
            self._build_collections(self._form["fields"], self._form["contents"])
        )
        self._form["parameters"]["metadata"]["version"] = self._version
        self._form["parameters"]["metadata"]["systematics"] = discovered_systematics
        self._form["parameters"]["__record__"] = "NtupleEvents"

    @classmethod
    def v1(cls, base_form: dict[str, Any]) -> Self:
        """Build the NtupleEvents

        For example, one can use ``NanoEventsFactory.from_root("file.root", schemaclass=NtupleSchema.v1)``
        to ensure NanoAODv7 compatibility.
        """
        return cls(base_form, version="1")

    def _apply_vector_fields(
        self, behavior_name: str, collection_content: dict[str, Any]
    ) -> None:
        """Materialize vector coordinate fields into collection_content in place.

        Keyed by behavior name so custom collections mapped via mixins
        (e.g. recojet_antikt4PFlow -> Jet) get the same treatment.
        Silently skips if the source field is absent (optional branches).
        Warns and skips if the target field already exists. [vector-field-exists]
        """
        for new_field, (source_field, fill_value) in self.full_like_items.get(
            behavior_name, {}
        ).items():
            if source_field not in collection_content:
                continue
            if new_field in collection_content:
                warnings.warn(
                    f"Field '{new_field}' already present in collection with behavior "
                    f"'{behavior_name}'; skipping materialization. [vector-field-exists]",
                    RuntimeWarning,
                    stacklevel=2,
                )
                continue
            collection_content[new_field] = transforms.full_like_from_content_form(
                collection_content[source_field], fill_value
            )
        for new_field, old_field in self.rename_items.get(behavior_name, {}).items():
            if old_field not in collection_content:
                continue
            if new_field in collection_content:
                warnings.warn(
                    f"Field '{new_field}' already present in collection with behavior "
                    f"'{behavior_name}'; skipping rename of '{old_field}'. [vector-field-exists]",
                    RuntimeWarning,
                    stacklevel=2,
                )
                continue
            collection_content[new_field] = collection_content.pop(old_field)
        for new_field, source_field in self.alias_items.get(behavior_name, {}).items():
            if source_field not in collection_content:
                continue
            if new_field in collection_content:
                warnings.warn(
                    f"Field '{new_field}' already present in collection with behavior "
                    f"'{behavior_name}'; skipping alias. [vector-field-exists]",
                    RuntimeWarning,
                    stacklevel=2,
                )
                continue
            collection_content[new_field] = collection_content[source_field]

    def _build_collections(
        self, field_names: list[str], input_contents: list[Any]
    ) -> tuple[KeysView[str], ValuesView[dict[str, Any]], list[str]]:
        branch_forms = dict(zip(field_names, input_contents, strict=True))

        # parse into high-level records (collections, list collections, and singletons)
        collections = {
            k.split("_")[0] for k in branch_forms if k not in self.singletons
        }
        collections -= self.event_ids
        collections -= set(self.singletons)

        # now handle any collections that we identified that are substrings of the items in the mixins
        # convert all valid branch_forms into strings to make the lookups a bit faster
        bf_str = ",".join(branch_forms.keys())
        for mixin in self.mixins:
            if mixin in collections:
                continue
            if f",{mixin}_" not in bf_str and not bf_str.startswith(f"{mixin}_"):
                continue
            if "_" in mixin:
                warnings.warn(
                    f"I identified a mixin that I did not automatically identify as a collection because it contained an underscore: '{mixin}'. I will add this to the known collections. To suppress this warning next time, please create your ntuples with collections without underscores. [mixin-underscore]",
                    RuntimeWarning,
                    stacklevel=2,
                )
            collections.add(mixin)
            for collection in list(collections):
                if mixin.startswith(f"{collection}_"):
                    warnings.warn(
                        f"I found a misidentified collection: '{collection}'. I will remove this from the known collections. To suppress this warning next time, please create your ntuples with collections that are not similarly named with underscores. [collection-subset]",
                        RuntimeWarning,
                        stacklevel=2,
                    )
                    collections.remove(collection)
                    break

        # rename needed because easyjet breaks the AMG assumptions
        # https://gitlab.cern.ch/easyjet/easyjet/-/issues/246
        for k in list(branch_forms):
            if "NOSYS" not in k:
                continue
            branch_forms[k.replace("_NOSYS", "") + "_NOSYS"] = branch_forms.pop(k)

        # these are collections with systematic variations
        try:
            subcollections = {
                k.split("__")[0].split("_", 1)[1].replace("_NOSYS", "")
                for k in branch_forms
                if "NOSYS" in k and k not in self.singletons
            }
        except IndexError as exc:
            msg = "One of the branches does not follow the assumed pattern for this schema. [invalid-branch-name]"
            raise RuntimeError(msg) from exc

        all_systematics = self._discover_systematics(
            branch_forms, collections, subcollections
        )

        # Pre-compute systematic branch patterns for O(1) lookups
        # This replaces the expensive O(m*s) nested condition checks
        systematic_branch_patterns = set()
        for collection in collections:
            for subcoll in subcollections:
                for sys in all_systematics:
                    if sys != "NOSYS":
                        systematic_branch_patterns.add(f"{collection}_{subcoll}_{sys}")

        # Check the presence of the event_ids
        missing_event_ids = [
            event_id for event_id in self.event_ids if event_id not in branch_forms
        ]

        missing_singletons = [
            singleton for singleton in self.singletons if singleton not in branch_forms
        ]

        if len(missing_event_ids) > 0:
            if self.error_missing_event_ids:
                msg = f"There are missing event ID fields: {missing_event_ids} \n\n\
                    The event ID fields {self.event_ids} are necessary to perform sub-run identification \
                    (e.g. for corrections and sub-dividing data during different detector conditions),\
                    to cross-validate MC and Data (i.e. matching events for comparison), and to generate event displays. \
                    It's advised to never drop these branches from the dataformat.\n\n\
                    This error can be demoted to a warning by setting the class level variable error_missing_event_ids to False."
                raise RuntimeError(msg)
            warnings.warn(
                f"Missing event_ids : {missing_event_ids}",
                RuntimeWarning,
                stacklevel=2,
            )

        if len(missing_singletons) > 0:
            # These singletons are simply branches we do not parse or handle
            # explicitly in atlas-schema (e.g. they are copied directly to the
            # output structure we provide you), however there can be false
            # positives when you submit multiple files with different branch
            # structures and this warning could be safely ignored.
            warnings.warn(
                f"Missing singletons : {missing_singletons}. [singleton-missing]",
                RuntimeWarning,
                stacklevel=2,
            )

        output = {}

        # first, register singletons (event-level, others)
        for name in {*self.event_ids, *self.singletons}:
            if name in [*missing_event_ids, *missing_singletons]:
                continue

            output[name] = branch_forms[name]

        # First, build nominal collections the traditional way
        nominal_collections = {}
        for collection_name in collections:
            collection_content = {}
            used = set()

            # Process subcollections with NOSYS variations
            for subname in subcollections:
                prefix = f"{collection_name}_{subname}_"
                nosys_branch = f"{prefix}NOSYS"

                if nosys_branch in branch_forms:
                    collection_content[subname] = branch_forms[nosys_branch]
                    used.add(nosys_branch)

            # Add non-systematic branches (like eta, phi that don't vary)
            for k, form in branch_forms.items():
                if (
                    k.startswith(collection_name + "_")
                    and k not in used
                    and "_NOSYS" not in k
                    and k
                    not in systematic_branch_patterns  # O(1) lookup instead of O(m*s)
                ):
                    field_name = k[len(collection_name) + 1 :]
                    if field_name not in collection_content:
                        collection_content[field_name] = form

            if collection_content:
                behavior = self.mixins.get(collection_name, "")
                if not behavior:
                    behavior = self.suggested_behavior(collection_name)
                    warnings.warn(
                        f"I found a collection with no defined mixin: '{collection_name}'. I will assume behavior: '{behavior}'. To suppress this warning next time, please define mixins for your custom collections. [mixin-undefined]",
                        RuntimeWarning,
                        stacklevel=2,
                    )
                self._apply_vector_fields(behavior, collection_content)
                nominal_collections[collection_name] = zip_forms(
                    collection_content, collection_name, record_name=behavior
                )
                nominal_collections[collection_name].setdefault("parameters", {})
                nominal_collections[collection_name]["parameters"].update(
                    {"collection_name": collection_name}
                )

        # Add nominal collections to output
        output.update(nominal_collections)

        # Now build systematic event structures
        for systematic in all_systematics:
            if systematic == "NOSYS":
                continue

            # Check which collections actually have this systematic variation
            systematic_collections = {}

            for collection_name in collections:
                # Check if this collection has any systematic branches for this systematic
                has_systematic_data = False
                collection_content = {}
                used = set()

                # Process subcollections with systematic variations
                for subname in subcollections:
                    prefix = f"{collection_name}_{subname}_"
                    target_branch = f"{prefix}{systematic}"
                    fallback_branch = f"{prefix}NOSYS"

                    if target_branch in branch_forms:
                        # Use the systematic variation
                        collection_content[subname] = branch_forms[target_branch]
                        used.add(target_branch)
                        has_systematic_data = True
                    elif fallback_branch in branch_forms:
                        # Fall back to nominal
                        collection_content[subname] = branch_forms[fallback_branch]
                        used.add(fallback_branch)

                # Add non-systematic branches
                for k, form in branch_forms.items():
                    if (
                        k.startswith(collection_name + "_")
                        and k not in used
                        and "_NOSYS" not in k
                        and k
                        not in systematic_branch_patterns  # O(1) lookup instead of O(m*s)
                    ):
                        field_name = k[len(collection_name) + 1 :]
                        if field_name not in collection_content:
                            collection_content[field_name] = form

                # If this collection has systematic data or fallback data, include it
                if collection_content:
                    behavior = self.mixins.get(collection_name, "")
                    if not behavior:
                        behavior = self.suggested_behavior(collection_name)
                        # Only warn once (for nominal collections)

                    # If no systematic data, use the nominal collection directly
                    if (
                        not has_systematic_data
                        and collection_name in nominal_collections
                    ):
                        systematic_collections[collection_name] = nominal_collections[
                            collection_name
                        ]
                    else:
                        # Build the systematic collection
                        self._apply_vector_fields(behavior, collection_content)
                        systematic_collections[collection_name] = zip_forms(
                            collection_content, collection_name, record_name=behavior
                        )
                        systematic_collections[collection_name].setdefault(
                            "parameters", {}
                        )
                        systematic_collections[collection_name]["parameters"].update(
                            {"collection_name": collection_name}
                        )

            # Only create systematic event if there are collections for it
            if systematic_collections:
                output[systematic] = {
                    "class": "RecordArray",
                    "contents": list(systematic_collections.values()),
                    "fields": list(systematic_collections.keys()),
                    "form_key": f"%21invalid%2C{systematic}",
                    "parameters": {
                        "__record__": "Systematic",
                        "metadata": {"systematic": systematic},
                    },
                }

        # Handle any remaining unrecognized branches as singletons
        processed_branches = set()
        # Add event IDs and explicit singletons
        processed_branches.update(self.event_ids)
        processed_branches.update(self.singletons)
        # Add collection-related branches
        for collection_name in collections:
            for branch_name in branch_forms:
                if branch_name.startswith(collection_name + "_"):
                    processed_branches.add(branch_name)

        # Find unrecognized branches
        for branch_name, form in branch_forms.items():
            if branch_name not in processed_branches:
                # This is an unrecognized branch - treat as singleton with warning
                warnings.warn(
                    f"I identified a branch that likely does not have any leaves: '{branch_name}'. I will treat this as a 'singleton'. To suppress this warning, add this branch to the singletons set. [singleton-undefined]",
                    RuntimeWarning,
                    stacklevel=2,
                )
                output[branch_name] = form

        # Return discovered systematics (excluding NOSYS/nominal)
        discovered_systematics = sorted([s for s in all_systematics if s != "NOSYS"])

        return output.keys(), output.values(), discovered_systematics

    def _discover_systematics(
        self,
        branch_forms: dict[str, Any],
        collections: set[str],
        subcollections: set[str],
    ) -> set[str]:
        """Extract systematic variations from branch names.

        Returns:
            set: Set of all systematic variation names found in branches
        """
        # Optimize systematic discovery: pre-index branches by pattern
        # This avoids O(n*m) nested loops in systematic discovery
        subcoll_patterns = {f"{subcoll}_" for subcoll in subcollections}

        all_systematics = set()
        for k in branch_forms:
            if not ("_" in k and k not in self.singletons):
                continue
            # Handle the pattern: collection_subcollection_systematic
            # where systematic can contain double underscores like "JET_EnergyResolution__1up"
            parts = k.split("_")
            if len(parts) < 3:
                continue
            # Find the collection and subcollection parts
            collection = parts[0]
            if collection not in collections:
                continue
            # Find where the subcollection ends by looking for a known pattern
            # The systematic starts after the subcollection
            remaining = "_".join(parts[1:])
            # Use optimized lookup instead of iterating all subcollections
            for pattern in subcoll_patterns:
                if remaining.startswith(pattern):
                    systematic = remaining[len(pattern) :]
                    if systematic and systematic != "NOSYS":
                        all_systematics.add(systematic)
                    break

        # Always include NOSYS as the nominal case
        all_systematics.add("NOSYS")
        return all_systematics

    @classmethod
    def behavior(cls) -> Behavior:
        """Behaviors necessary to implement this schema

        Returns:
            dict[str | tuple['*', str], type[awkward.Record]]: an :data:`awkward.behavior` dictionary
        """
        return roaster

    @classmethod
    def suggested_behavior(cls, key: str, cutoff: float = 0.4) -> str:
        """
        Suggest e behavior to use for a provided collection or branch name.

        Default behavior: :class:`~coffea.nanoevents.methods.base.NanoCollection`.

        Note:
            If :attr:`identify_closest_behavior` is ``False``, then this function will return the default behavior ``NanoCollection``.

        Warning:
            If no behavior is found above the *cutoff* score, then this function will return the default behavior.

        Args:
            key (str): collection name to suggest a matching behavior for
            cutoff (float): o ptional argument cutoff (default ``0.4``) is a float in the range ``[0, 1]``. Possibilities that don't score at least that similar to *key* are ignored.

        Returns:
            str: suggested behavior to use by string

        Example:
            >>> from atlas_schema.schema import NtupleSchema
            >>> NtupleSchema.suggested_behavior("truthjet")
            'Jet'
            >>> NtupleSchema.suggested_behavior("SignalElectron")
            'Electron'
            >>> NtupleSchema.suggested_behavior("generatorWeight")
            'Weight'
            >>> NtupleSchema.suggested_behavior("aVeryStrangelyNamedBranchWithNoMatch")
            'NanoCollection'
        """
        if cls.identify_closest_behavior:
            # lowercase everything to do case-insensitive matching
            behaviors = [b for b in cls.behavior() if isinstance(b, str)]
            behaviors_l = [b.lower() for b in behaviors]
            results = difflib.get_close_matches(
                key.lower(), behaviors_l, n=1, cutoff=cutoff
            )
            if not results:
                return cls.default_behavior

            behavior = results[0]
            # need to identify the index and return the unlowered version
            return behaviors[behaviors_l.index(behavior)]
        return cls.default_behavior
