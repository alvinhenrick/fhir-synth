# CHANGELOG

<!-- version list -->

## v2.12.3 (2027-01-01)

### Bug Fixes

- **cli**: Rerun fhir-synth run at 200 patients too
  ([`074a9df`](https://github.com/alvinhenrick/fhir-synth/commit/074a9df3be8d89d25a9f18ae578764375921a3c8))


## v2.12.2 (2027-01-01)

### Bug Fixes

- **mcp**: Rerun run_generator at 200 patients; add pregnancy glucose codes
  ([`197ce8b`](https://github.com/alvinhenrick/fhir-synth/commit/197ce8b23ae6691b0560ab4a209f3e2265e09265))

### Chores

- Drop `from __future__ import annotations`
  ([`d3130ba`](https://github.com/alvinhenrick/fhir-synth/commit/d3130ba1cc4b486e941fd4eaeff5846ffe73e3ba))

- **eval**: Automate the host arm over MCP; add three patient-story cases
  ([`317217d`](https://github.com/alvinhenrick/fhir-synth/commit/317217d74cbd39e1fb44bd68d31a668211ac1947))

- **eval**: Fix two per-patient scorer gaps; contract experiment v2
  ([`46943d1`](https://github.com/alvinhenrick/fhir-synth/commit/46943d1fdf53a9a28ffbf06e6403c6ac80f12842))

### Documentation

- Bring the README and docs up to date
  ([`d70f6e4`](https://github.com/alvinhenrick/fhir-synth/commit/d70f6e47e3517d977ce2d0a4e13f9151a3cad040))


## v2.12.1 (2026-12-17)

### Bug Fixes

- **notes**: A clinician's name is not another patient's
  ([`997bbc2`](https://github.com/alvinhenrick/fhir-synth/commit/997bbc2206ba71d5e0b93cee1863f1a5e2bbf6a3))

### Chores

- **eval**: Add a patient-story case, scored by the story check
  ([`3a96e1e`](https://github.com/alvinhenrick/fhir-synth/commit/3a96e1e8ad8c8d5e476bf23928074b5d9de38b8c))

### Documentation

- V2.12.0 eval results
  ([`0831a9c`](https://github.com/alvinhenrick/fhir-synth/commit/0831a9c1be49346239ad144fd0a02d555b42bcaf))


## v2.12.0 (2026-12-16)

### Documentation

- V2.11.3 eval results
  ([`c4475f6`](https://github.com/alvinhenrick/fhir-synth/commit/c4475f6ee3b738238be726dd069c640171de1f22))

### Features

- Patient-story skill, its story check, and the generator's ANCHOR in run output
  ([`fd64120`](https://github.com/alvinhenrick/fhir-synth/commit/fd641209db3497529f3defff752c3cc66544cdc9))


## v2.11.3 (2026-12-15)

### Bug Fixes

- Correct drug and procedure codes in the skills, and count duplicates inside n
  ([`ae26b1e`](https://github.com/alvinhenrick/fhir-synth/commit/ae26b1e5faf417e6a4f4cd0fe13892f1abbd7aed))


## v2.11.2 (2026-12-14)

### Bug Fixes

- Verified code tables in the skills, and wrong skill codes fixed
  ([`12f68bf`](https://github.com/alvinhenrick/fhir-synth/commit/12f68bf4acb9208590cb1dd8181e57bf57fa97a6))

### Chores

- **eval**: Don't require MMR from infants who aren't due yet
  ([`66b260f`](https://github.com/alvinhenrick/fhir-synth/commit/66b260f106ec319fc195ca41636353fd1e50581c))

### Documentation

- V2.11.1 eval results
  ([`66416c4`](https://github.com/alvinhenrick/fhir-synth/commit/66416c497826e281322ba5d7644132d81a840909))


## v2.11.1 (2026-12-14)

### Bug Fixes

- Let skill selection pick up to six skills
  ([`9006170`](https://github.com/alvinhenrick/fhir-synth/commit/900617045d369a15da6f2fade735e99def38a532))


## v2.11.0 (2026-12-14)

### Code Style

- Format the contract example (ruff formats Python blocks in Markdown)
  ([`11a5637`](https://github.com/alvinhenrick/fhir-synth/commit/11a5637fe2563a4e4dc64f6d4ec69afe83f6615c))

### Features

- Generators write plain dicts, not model objects
  ([`306b134`](https://github.com/alvinhenrick/fhir-synth/commit/306b13407383b31c9e985ae485be4981cb9ca436))


## v2.10.0 (2026-12-14)

### Features

- Skill checks, starting with clinical notes
  ([`9a6dedc`](https://github.com/alvinhenrick/fhir-synth/commit/9a6dedcb63b8ae64d3f3e5243d2ca360e82a610f))


## v2.9.5 (2026-12-14)

### Bug Fixes

- Stop steering models to wrong codes, and score trajectories per code
  ([`cdc08ee`](https://github.com/alvinhenrick/fhir-synth/commit/cdc08eead4d27e05b77556541ff084c4f31c50e8))

### Documentation

- Add the v2.9 baseline to the Evaluation page
  ([`4a09311`](https://github.com/alvinhenrick/fhir-synth/commit/4a09311a65c4c20c05971b3306fc2d70ae5a61b3))


## v2.9.4 (2026-12-14)

### Bug Fixes

- List every optional field in the spec given to the model
  ([`b0404eb`](https://github.com/alvinhenrick/fhir-synth/commit/b0404eb068099a6f24ccd9a880b2be5cdccecb1e))


## v2.9.3 (2026-12-14)

### Bug Fixes

- Score fixed counts at n only, and report non-JSON values
  ([`ad96afa`](https://github.com/alvinhenrick/fhir-synth/commit/ad96afae8970d3ba21cb24b018850a6403210cf3))


## v2.9.2 (2026-12-14)

### Bug Fixes

- Tell the model when its references needed repair
  ([`7d221ca`](https://github.com/alvinhenrick/fhir-synth/commit/7d221ca2623125a943076e1069242eec82d2ce4a))


## v2.9.1 (2026-12-14)

### Bug Fixes

- Probe a second seed and record why each attempt was rejected
  ([`1fb09af`](https://github.com/alvinhenrick/fhir-synth/commit/1fb09afabe70d71614028734b81ab78128db1f3d))


## v2.9.0 (2026-12-14)

### Bug Fixes

- Enforce patient-level evaluation at both cohort sizes and isolate FHIR bundles
  ([`d11a999`](https://github.com/alvinhenrick/fhir-synth/commit/d11a9990d67e0f2ca1a2e3949f89f309e3b92d69))

- Let htn-meds pass and stop failing runs for repaired references
  ([`cb8e553`](https://github.com/alvinhenrick/fhir-synth/commit/cb8e5533b53d04e4fbfdb22479388e04a29c8433))

### Documentation

- Add the v2.8 full eval runs to the Evaluation page
  ([`6d48e43`](https://github.com/alvinhenrick/fhir-synth/commit/6d48e439d1c46536f3e2453b05303bab1970a0cc))

### Features

- Keep the synthetic prompt with agent-generated code and preview CLI samples
  ([`cf81f56`](https://github.com/alvinhenrick/fhir-synth/commit/cf81f568b07336e91ad4268aa57d5a97667ad3c1))


## v2.8.3 (2026-12-13)

### Bug Fixes

- Hint nested FHIR classes reached by their short name
  ([`35bc201`](https://github.com/alvinhenrick/fhir-synth/commit/35bc20116429294289cd209782a5cb0145c9d50d))


## v2.8.2 (2026-12-12)

### Bug Fixes

- Name the generator line in sandbox errors
  ([`a86b3e3`](https://github.com/alvinhenrick/fhir-synth/commit/a86b3e351326273362e390629df7b189ee0af8fd))


## v2.8.1 (2026-12-12)

### Bug Fixes

- Build each note's answer key while writing the note
  ([`1c68473`](https://github.com/alvinhenrick/fhir-synth/commit/1c68473fe8371953aee420303724f61143c11b3d))


## v2.8.0 (2026-12-12)

### Documentation

- Show the last four full eval runs as a range
  ([`925e130`](https://github.com/alvinhenrick/fhir-synth/commit/925e130d7a8a83bb0da184d90f0cad4006eb9d48))

### Features

- Reject clinically impossible data in validate()
  ([`4db9440`](https://github.com/alvinhenrick/fhir-synth/commit/4db94408bf120a72e290befef3b07b34800e7ac8))


## v2.7.5 (2026-12-12)

### Bug Fixes

- **skills**: A patient with a disease gets a Condition for it
  ([`2442f26`](https://github.com/alvinhenrick/fhir-synth/commit/2442f267ae7eb7be1efbb255fd36071db8523871))

### Documentation

- Refresh eval numbers from the v2.7.4 full run
  ([`d278c30`](https://github.com/alvinhenrick/fhir-synth/commit/d278c301ce2f6da4443c9fdbef9e417ed6a09132))


## v2.7.4 (2026-12-12)

### Bug Fixes

- **checks**: Flag helper(new_id()) when the helper calls new_id
  ([`4649100`](https://github.com/alvinhenrick/fhir-synth/commit/4649100bfab8ce8f0eda95dc269098efefe3a63f))


## v2.7.3 (2026-12-12)

### Bug Fixes

- **generate**: Tell the model when its reply was cut off
  ([`73a3341`](https://github.com/alvinhenrick/fhir-synth/commit/73a3341a0e1b73b0e9f1e1655a147a845928004d))

- **skills**: Add deaths only when asked, dated after the last event
  ([`9e2cdd0`](https://github.com/alvinhenrick/fhir-synth/commit/9e2cdd080615e6fc5162b874675062a30a98cb84))


## v2.7.2 (2026-12-12)

### Bug Fixes

- **skills**: Never give a Feb 29 birthday
  ([`051c2b2`](https://github.com/alvinhenrick/fhir-synth/commit/051c2b2b480c110b0fe76f0dd5e7494cd51696b2))

### Documentation

- Add an Evaluation page
  ([`867930a`](https://github.com/alvinhenrick/fhir-synth/commit/867930af9c3cb24dfbbda26a528426845984ece8))

- Refresh eval numbers from the v2.7.1 full run
  ([`d89d6ac`](https://github.com/alvinhenrick/fhir-synth/commit/d89d6ac96c993f250ccb640565e4fe1d15c43c51))


## v2.7.1 (2026-12-12)

### Bug Fixes

- **skills**: Keep sampled ages inside the requested range
  ([`3f69384`](https://github.com/alvinhenrick/fhir-synth/commit/3f69384a75391daf972c72c4ecdbc5845097f16a))

### Documentation

- Match the docs to what the code does
  ([`e109429`](https://github.com/alvinhenrick/fhir-synth/commit/e109429c856354aee3cc69902b135a80dc26bb61))

- **examples**: Use a generic acme.example.org domain in meta-acme.yaml
  ([`ae3eeb4`](https://github.com/alvinhenrick/fhir-synth/commit/ae3eeb4d52f2d8fd6eaaa46fe750f69af76b28bf))


## v2.7.0 (2026-12-11)

### Documentation

- A runnable example generator, and an accurate eval summary
  ([`6a7bfba`](https://github.com/alvinhenrick/fhir-synth/commit/6a7bfba04d115c126ef2a4a2f3104870aaffce83))

### Features

- **cli**: Add --version, and report the version from the MCP server
  ([`7438c5a`](https://github.com/alvinhenrick/fhir-synth/commit/7438c5aa87be991279ddca59879c7028af28262b))


## v2.6.0 (2026-12-11)

### Features

- **generate**: The probe checks the patient count too
  ([`e7ab313`](https://github.com/alvinhenrick/fhir-synth/commit/e7ab3138ec833d38bf900d6ef5165e928d34c892))

- **validation**: Reject events outside the patient's life
  ([`1b1d862`](https://github.com/alvinhenrick/fhir-synth/commit/1b1d8622d6ab8a74521405062791fd922505e533))

### Testing

- **eval**: Run each headless case 3 times and report pass rates
  ([`42c4235`](https://github.com/alvinhenrick/fhir-synth/commit/42c423566faa9b74c55247e00060ccffa199f043))


## v2.5.0 (2026-12-11)

### Features

- **generate**: Check a passing generator at 200 patients
  ([`e88493b`](https://github.com/alvinhenrick/fhir-synth/commit/e88493bd4a1cc29ff85658f5187c752ae2b4749e))


## v2.4.2 (2026-12-11)

### Bug Fixes

- **validation**: Check a nested status against its own values
  ([`eee36cf`](https://github.com/alvinhenrick/fhir-synth/commit/eee36cfc2efd55b91777997fd7987bb51b383b67))


## v2.4.1 (2026-12-11)

### Bug Fixes

- **skills**: Teach the CareTeam resource
  ([`ffe6782`](https://github.com/alvinhenrick/fhir-synth/commit/ffe678242cce6374f3fba89afda0d6801275add0))


## v2.4.0 (2026-12-11)

### Bug Fixes

- **validation**: A namesake isn't another patient in a note
  ([`320920e`](https://github.com/alvinhenrick/fhir-synth/commit/320920e1dab7083d9ef32f6a2ab469e1a158d50a))

### Features

- **validation**: A started answer key must cover what the note names
  ([`4062a81`](https://github.com/alvinhenrick/fhir-synth/commit/4062a81056102746ffcd49964459485bd6eb7b75))


## v2.3.0 (2026-12-11)

### Features

- Clinical notes that agree with the coded data, with an answer key
  ([`25d400c`](https://github.com/alvinhenrick/fhir-synth/commit/25d400cd8b5d51a60c48304eec31f3816b32fa3f))


## v2.2.1 (2026-12-11)

### Bug Fixes

- Pick given names that match the patient's gender
  ([`cfa83ec`](https://github.com/alvinhenrick/fhir-synth/commit/cfa83ec85e9600cb3bbf515274dae7c764ea8082))

### Testing

- **eval**: Save plausibility judge verdicts and reasons
  ([`f3fa3a6`](https://github.com/alvinhenrick/fhir-synth/commit/f3fa3a68baf09a6683cf83bd26c8b233ecd3b663))


## v2.2.0 (2026-12-11)

### Features

- Ground generated populations in real-world numbers
  ([`7f48e1a`](https://github.com/alvinhenrick/fhir-synth/commit/7f48e1a0e882643cdfb46b2ff87a9f8cef1dd1b1))

### Testing

- **eval**: Measure fidelity against real-world references
  ([`e47a383`](https://github.com/alvinhenrick/fhir-synth/commit/e47a383b24708e9fd8023d345e3a2d83f94c9ccc))


## v2.1.0 (2026-12-10)

### Continuous Integration

- Only build and publish when semantic-release made a release
  ([`4701130`](https://github.com/alvinhenrick/fhir-synth/commit/4701130c21981bdf21e371f6ef0c3bca8cb3c7c3))

### Documentation

- Present the design, drop the v2 working notes
  ([`ffc730b`](https://github.com/alvinhenrick/fhir-synth/commit/ffc730b4e6dc0c21106bc7c99e3ef6a2307840ff))

### Features

- Reject codes that can't be real, and measure realism in the eval
  ([`21dba3c`](https://github.com/alvinhenrick/fhir-synth/commit/21dba3c428dd808d445e41c7966924aef4bcc014))


## v2.0.0 (2026-12-09)

### Documentation

- Replace ASCII sketch with Mermaid diagrams
  ([`e1d157a`](https://github.com/alvinhenrick/fhir-synth/commit/e1d157a5d11c0231853ffa26eeb1f41ed43de11f))

### Features

- Rebuild around agent-written, deterministic generators
  ([`447da02`](https://github.com/alvinhenrick/fhir-synth/commit/447da026733ff9f5219819ff9886fec87374b4d3))

### Breaking Changes

- Removed the DSPy pipeline, `optimize`, `codegen` and `bundle` commands, the fhir-synth-mcp entry
  point, FHIR_SYNTH_* env vars, the e2b/blaxel executors and bespoke Bedrock support. `generate` now
  needs the [llm] extra and --model. Python modules moved: code_generator, pipeline, bundle,
  fhir_utils and llm are gone; use fhir_synth.runner, fhir_synth.validation, fhir_synth.output and
  fhir_synth.spec.


## v1.21.0 (2026-05-25)


## v1.20.0 (2026-05-21)

### Features

- Add comprehensive unit tests for skill-directory resolution in MCP server
  ([`c8a4bd7`](https://github.com/alvinhenrick/fhir-synth/commit/c8a4bd788bbc6839f26cc13fc1314186ffd82d3e))

- Enhance skill directory resolution and logging for improved user experience
  ([`58a23c9`](https://github.com/alvinhenrick/fhir-synth/commit/58a23c9a81131d37f8853aab70177b83bd0ee274))

- Introduce async `MCPReporter` for progress tracking, enhance validation and error reporting in
  generation pipelines
  ([`f1ec81d`](https://github.com/alvinhenrick/fhir-synth/commit/f1ec81df15bfcf1f2faa5dd39114ac021f8945a4))

### Refactoring

- Extract shared validation logic into `report_validation_results`, update pipelines and CLI for
  reuse
  ([`abc33ee`](https://github.com/alvinhenrick/fhir-synth/commit/abc33ee5930578ec011646006686d0e0cbd09c7c))

- Format `validate_fhir_bundle` method signature for improved readability
  ([`dc44504`](https://github.com/alvinhenrick/fhir-synth/commit/dc445047464240e9d0514b780c3ee2d6bfb9db48))

- Inline multi-line f-strings for improved readability and consistency
  ([`57c5679`](https://github.com/alvinhenrick/fhir-synth/commit/57c567942a6d34fdedb67b5a54ac4d3151d2a2d8))

- Replace FAISS-based skill selector with `fastembed` semantic selector, update core dependencies
  and docs
  ([`b305172`](https://github.com/alvinhenrick/fhir-synth/commit/b3051725d98e20af87063ed2a326f88120756427))

- Update `Context` type annotations for improved type specificity across MCP server methods
  ([`dd9997e`](https://github.com/alvinhenrick/fhir-synth/commit/dd9997ebb40bc82b98d7856c4e2697186099b799))


## v1.19.0 (2026-05-16)

### Features

- Add `meta_config` support to MCP server for applying metadata to generated FHIR resources
  ([`9c25c0f`](https://github.com/alvinhenrick/fhir-synth/commit/9c25c0f6773588bcea0ad1892db6a11ad4087217))


## v1.18.0 (2026-05-16)

### Features

- Add MCP server to expose FHIR Synth as Claude tools, update dependencies, and include bundled DSPy
  programs
  ([`86bd2be`](https://github.com/alvinhenrick/fhir-synth/commit/86bd2be1b4f0e59f617e8ed8677a777835a7bcec))

- Add retry mechanism for code synthesis and execution in pipeline, enable configurable max_retries
  ([`c16f3a2`](https://github.com/alvinhenrick/fhir-synth/commit/c16f3a29627e1f33a75790c043fc60c6c16fa675))

### Refactoring

- Delegate API key resolution to LiteLLM, remove redundant env var mapping logic
  ([`5682651`](https://github.com/alvinhenrick/fhir-synth/commit/5682651ec0b08c58c6c7ce86a774dde54f8a4d31))

- Remove deprecated `keywords` field from all skills, update selectors to rely on `description` and
  `resource_types` for skill matching
  ([`09017f1`](https://github.com/alvinhenrick/fhir-synth/commit/09017f15ebf7b9023ea326bfa2701d298281cd55))

- Remove deprecated `keywords` field from all skills, update selectors to rely on `description` and
  `resource_types` for skill matching
  ([`2d16ea9`](https://github.com/alvinhenrick/fhir-synth/commit/2d16ea9039a9d4a67c546e7a177205f63d25c692))

- Remove deprecated `keywords` field from all skills, update selectors to rely on `description` and
  `resource_types` for skill matching
  ([`9042520`](https://github.com/alvinhenrick/fhir-synth/commit/904252041bcb3b0c43fae649fc2a34da64fa2302))

- Simplify mypy overrides by removing unnecessary wildcard module entries
  ([`5655409`](https://github.com/alvinhenrick/fhir-synth/commit/5655409796a82cf58d4eca4f9ac16b3a474fd178))

- Simplify mypy overrides by removing unnecessary wildcard module entries
  ([`4cef860`](https://github.com/alvinhenrick/fhir-synth/commit/4cef860cc8f68e670005c49df5bd58c26d8350fa))


## v1.17.0 (2026-04-11)

### Features

- Add /runs/ directory to .gitignore to exclude run artifacts
  ([`66e7979`](https://github.com/alvinhenrick/fhir-synth/commit/66e79795aa94c362df28d2b767a30b587ce0a02e))

- Add examples of compiled programs in pipeline documentation
  ([`77a1db5`](https://github.com/alvinhenrick/fhir-synth/commit/77a1db5ffa80d60fe87f92f785aaba699662a327))

- Rename optimized_pipeline.json to bootstrap_few_shot.json for clarity
  ([`9e50fc9`](https://github.com/alvinhenrick/fhir-synth/commit/9e50fc97fc4adfb82f47a36c3c3b9718a80428bc))


## v1.16.0 (2026-04-11)

### Features

- Add FHIR type enforcement and backbone introspection for improved data validation in fhir_spec
  ([`7ca94e7`](https://github.com/alvinhenrick/fhir-synth/commit/7ca94e702ef701a9584d70f181e3dbab6a0b788c))


## v1.15.0 (2026-04-10)

### Features

- Format max_demos option for improved readability in DSPy CLI
  ([`e4896b8`](https://github.com/alvinhenrick/fhir-synth/commit/e4896b813ee89603589c0f3428ccc2c98d45abf4))

- Format max_demos option for improved readability in DSPy CLI
  ([`ebbbb1f`](https://github.com/alvinhenrick/fhir-synth/commit/ebbbb1f4c1a9f2c7795ecc3af0943e4d102a1a87))


## v1.14.0 (2026-04-10)

### Bug Fixes

- Correct markdown formatting in docstrings for consistency
  ([`205e0a9`](https://github.com/alvinhenrick/fhir-synth/commit/205e0a9fc3b345e79622ecb50d671c7eef69522d))

### Features

- Add guidelines for handling future imports and enhance US Core must-support field references
  ([`730ec72`](https://github.com/alvinhenrick/fhir-synth/commit/730ec7232cdedd81f05055ebf45c271c4c5367f1))

- Add MIPROv2 optimizer option to DSPy CLI for enhanced pipeline optimization
  ([`2adc66d`](https://github.com/alvinhenrick/fhir-synth/commit/2adc66d613c330d0f55ba4f9788cc1e6ae392ac8))

- Add PlannedResource model and enhance ClinicalPlan with additional FHIR resources
  ([`ce0f0aa`](https://github.com/alvinhenrick/fhir-synth/commit/ce0f0aa898609e457215ae2f41335477db597622))

- Add requirement for requester in MedicationRequest to reference prescribing Practitioner
  ([`5b4b9b7`](https://github.com/alvinhenrick/fhir-synth/commit/5b4b9b7074aed77759f3706e2e66c1e695cd59e9))

- Add two-stage DSPy pipeline with quality evaluation
  ([`debf853`](https://github.com/alvinhenrick/fhir-synth/commit/debf853baeec6594ec827c89c183b40f764fefb7))

- Enhance DSPy CLI options and improve plan serialization in dspy_modules
  ([`e4cb9ef`](https://github.com/alvinhenrick/fhir-synth/commit/e4cb9ef108997821c11751c70b5740d7d341ad46))

- Enhance DSPy documentation with optimization commands and usage examples
  ([`0fcd12a`](https://github.com/alvinhenrick/fhir-synth/commit/0fcd12ac2144bef70653f062a9e8ba36de34c5c9))

- Enhance pipeline output with selected skills summary
  ([`f27d1de`](https://github.com/alvinhenrick/fhir-synth/commit/f27d1de97a3a7188d5870828c7c77b23fc35f735))

- Enhance pipeline output with selected skills summary
  ([`30f7a29`](https://github.com/alvinhenrick/fhir-synth/commit/30f7a29ebfeb8949fb7a8095a4e217da5b30ae6e))

- Format max_demos option for improved readability in DSPy CLI
  ([`269e4d5`](https://github.com/alvinhenrick/fhir-synth/commit/269e4d53de8e490546f8a209f295132b857ab368))

- Implement dynamic output path for optimized pipeline in DSPy CLI
  ([`6c526e8`](https://github.com/alvinhenrick/fhir-synth/commit/6c526e8f62674ad526f3abe8ef9e56d719fbe458))

- Implement PlanEnricher for FHIR resource dependency enrichment in ClinicalPlan
  ([`000773c`](https://github.com/alvinhenrick/fhir-synth/commit/000773cb1ec9288951d2bcd8f6ed4e4d0071bad0))

- Implement PlanEnricher for FHIR resource dependency enrichment in ClinicalPlan
  ([`6dac15a`](https://github.com/alvinhenrick/fhir-synth/commit/6dac15ac04c6f303bf6d4fe2592a2905dd1c165e))

- Implement two-stage DSPy pipeline for enhanced clinical planning and code synthesis
  ([`3c8724e`](https://github.com/alvinhenrick/fhir-synth/commit/3c8724e0cba044139a2d51670132dac988981712))

- Implement two-stage DSPy pipeline for enhanced clinical planning and code synthesis
  ([`5d5c38c`](https://github.com/alvinhenrick/fhir-synth/commit/5d5c38c84c066de54a4baa5b8bfa44cf4d575fe4))

- Implement two-stage DSPy pipeline with enhanced ClinicalPlan parsing
  ([`c2f47d8`](https://github.com/alvinhenrick/fhir-synth/commit/c2f47d8047645adf134dc2cc6d573c9ee69ba827))

- Improve code formatting and consistency across multiple files
  ([`b8e96ab`](https://github.com/alvinhenrick/fhir-synth/commit/b8e96abcf8e1f3c4e259bc40fa5d522d26533eb4))

- Improve code formatting and consistency across multiple files
  ([`c3959e9`](https://github.com/alvinhenrick/fhir-synth/commit/c3959e95e20e4f9a5423c23bfd901195b689a4a5))

- Integrate CodeGenerator for applying metadata from YAML config
  ([`2d94f19`](https://github.com/alvinhenrick/fhir-synth/commit/2d94f1930958428cc281626a01291c14090e178a))

- Refactor imports and clean up code formatting across multiple files
  ([`035dcca`](https://github.com/alvinhenrick/fhir-synth/commit/035dcca5496fcecb191e34e4320b7adabe3665f3))

- Remove unnecessary future annotations imports across multiple files
  ([`fe50a47`](https://github.com/alvinhenrick/fhir-synth/commit/fe50a470f8b1e49d17b686734ae1cb99d7a838aa))

- Update .gitignore to exclude skills directory and example metadata file
  ([`a206b41`](https://github.com/alvinhenrick/fhir-synth/commit/a206b418aef014543a2118eb2ac525e920dbe6c6))

- Update docstring formatting to use backticks for inline code references
  ([`6e275cc`](https://github.com/alvinhenrick/fhir-synth/commit/6e275cc70040f84e46b5dfb4b82eb94e08221abd))

- Update docstring formatting to use backticks for inline code references
  ([`3754476`](https://github.com/alvinhenrick/fhir-synth/commit/37544760663a56f70081106876cff2a0b79572c1))

- Update DSPy CLI documentation and implementation for uncompiled pipeline usage
  ([`087f87b`](https://github.com/alvinhenrick/fhir-synth/commit/087f87b275c01bc0de07631ef8233d846f5d7848))

- Update MIPROv2 optimizer options to include intensity levels in DSPy CLI
  ([`78ba26d`](https://github.com/alvinhenrick/fhir-synth/commit/78ba26df55239b1c9c1f25744411082d3586be28))


## v1.13.0 (2026-04-04)

### Bug Fixes

- Clean up formatting and remove unnecessary newlines in multiple files
  ([`60e9f47`](https://github.com/alvinhenrick/fhir-synth/commit/60e9f476d603f2bb689b5354763c6cbee3565926))

### Features

- Add reference repair and US Core compliance validation to CLI
  ([`351588c`](https://github.com/alvinhenrick/fhir-synth/commit/351588c0c8d89e2924c71327111813f6ec7b242c))


## v1.12.0 (2026-04-03)

### Bug Fixes

- Update mypy configuration to simplify module overrides for boto3
  ([`cb630f7`](https://github.com/alvinhenrick/fhir-synth/commit/cb630f71a8a25b9a0b2a0bffff07b3b27079bd4f))

### Documentation

- Update CLI documentation for output structure and executor options
  ([`6911a04`](https://github.com/alvinhenrick/fhir-synth/commit/6911a04d079c5d6e8826739304bc964606adac1f))

### Features

- Deduplicate metadata values in resource overlay
  ([`6ca4269`](https://github.com/alvinhenrick/fhir-synth/commit/6ca42692333ce5487df974d81958f243a6b7575f))


## v1.11.0 (2026-04-03)

### Features

- Auto-generate unique run names and improve output handling in CLI
  ([`4f316a7`](https://github.com/alvinhenrick/fhir-synth/commit/4f316a7113179aa662707071e125a5f619449440))

- Update output structure to save all artifacts in a unique run directory
  ([`40248d4`](https://github.com/alvinhenrick/fhir-synth/commit/40248d49116f1cf8a0fabd4f3f498a68a25d732c))

### Refactoring

- Enhance FHIR validation with improved error handling and code clarity
  ([`9126967`](https://github.com/alvinhenrick/fhir-synth/commit/91269679d9b37c5b6a6752cd0c24a0bf4282d6ce))


## v1.10.1 (2026-04-01)

### Bug Fixes

- Detect and prevent FHIR choice-type [x] mutual exclusion violations
  ([`af0aacd`](https://github.com/alvinhenrick/fhir-synth/commit/af0aacdf288bd3c15b895b6673b252fbc2faf87c))

### Refactoring

- Improve type hints and formatting in FHIR validation functions
  ([`effe7fe`](https://github.com/alvinhenrick/fhir-synth/commit/effe7fedb97091ae3508bd83b6c2d68ee2afd259))


## v1.10.0 (2026-04-01)

### Features

- Add CLI logging for skill discovery and selection
  ([`c391c74`](https://github.com/alvinhenrick/fhir-synth/commit/c391c7469bf3bf7350a410d6bc3dc68b13819afa))


## v1.9.0 (2026-04-01)

### Features

- Add support for choice-type [x] fields in FHIR specification and introspection
  ([`e4742da`](https://github.com/alvinhenrick/fhir-synth/commit/e4742daf53e8e15d2255478d510b7cdf59d586de))

### Refactoring

- Improve variable naming for clarity in test_fhir_spec.py
  ([`b63ef66`](https://github.com/alvinhenrick/fhir-synth/commit/b63ef66e21656654efab3b3f4b25c22acf4588db))

- Streamline dictionary comprehension in choice_required_groups method
  ([`cf5873a`](https://github.com/alvinhenrick/fhir-synth/commit/cf5873a4aefef8fbfedb043ce2039c1aec2268b4))


## v1.8.0 (2026-03-30)

### Features

- Add 'dateutil' to allowed module prefixes in constants.py
  ([`d00fe4e`](https://github.com/alvinhenrick/fhir-synth/commit/d00fe4e80244b5f6214f0a2bc90b0c793b1f1e84))

- Enhance Docker executor with dynamic port assignment and cleanup of stale containers
  ([`960b778`](https://github.com/alvinhenrick/fhir-synth/commit/960b778aeecc328ffc98bece19a413dbff38b8d0))


## v1.7.0 (2026-03-29)

### Chores

- Remove unnecessary blank line in test_executor.py
  ([`0c8a0da`](https://github.com/alvinhenrick/fhir-synth/commit/0c8a0da67b5b7941784bdc98a5ad99b986d145f6))

### Features

- Remove blaxel_sandbox option from executor and CLI; update documentation accordingly
  ([`1207adb`](https://github.com/alvinhenrick/fhir-synth/commit/1207adbef091910f4fad717c0677c88bbd4e6564))

- Remove docker_host and docker_port options from executor and CLI; update documentation accordingly
  ([`d21d37a`](https://github.com/alvinhenrick/fhir-synth/commit/d21d37a168f4bac6a582e78106c97c4fb56b49bf))

- Update .env.example to clarify executor backends and usage instructions
  ([`bf60722`](https://github.com/alvinhenrick/fhir-synth/commit/bf60722266c54fe9539af10b7bbfe86bfba243a4))

- Update .env.example to streamline executor backend instructions
  ([`c81835e`](https://github.com/alvinhenrick/fhir-synth/commit/c81835ed73b9880f62e7a110e199e1b0f015da99))


## v1.6.1 (2026-03-18)


## v1.6.0 (2026-03-15)

### Bug Fixes

- Improve comments and documentation clarity in cli.py, fhir_spec.py, loader.py, and selector.py
  ([`cd0314b`](https://github.com/alvinhenrick/fhir-synth/commit/cd0314b1139f50aac4a116a3fe33fa2ed5add539))

### Chores

- Set FORCE_JAVASCRIPT_ACTIONS_TO_NODE24 environment variable in CI workflows
  ([`33f4eca`](https://github.com/alvinhenrick/fhir-synth/commit/33f4ecabcb0ab513a05480e52c522761e24237fa))

- Update GitHub Actions to use latest versions of checkout, setup-python, and upload-artifact
  ([`833ab56`](https://github.com/alvinhenrick/fhir-synth/commit/833ab56d8a174ca0827eeb5d34978dc89cfe09fa))

### Features

- Add Skills System documentation and improve skill discovery in index and mkdocs
  ([`3760246`](https://github.com/alvinhenrick/fhir-synth/commit/376024699e25c4ba5709d8c9f3e636181f3775ea))

- Enhance code generation with context resources and improve FHIR validation
  ([`dc70670`](https://github.com/alvinhenrick/fhir-synth/commit/dc706702e3c6835309270d07a0dc4d511d70405f))

- Enhance FHIR validation with strict mode, required fields, and cardinality checks
  ([`e7ddee3`](https://github.com/alvinhenrick/fhir-synth/commit/e7ddee3abed3ccfc8109f4b8309311d42218058f))

- Implement skills system with modular SKILL.md files for clinical knowledge and enhance prompt
  assembly with skill selection
  ([`79aadcf`](https://github.com/alvinhenrick/fhir-synth/commit/79aadcf23f1946f001e615c3584e83a748078b24))

### Refactoring

- Remove unused development dependencies from pyproject.toml
  ([`9ce28e5`](https://github.com/alvinhenrick/fhir-synth/commit/9ce28e5653a390bf99f64aae0def44d1141945bc))

- Rename test methods for consistency and clarity in test files
  ([`fe86a51`](https://github.com/alvinhenrick/fhir-synth/commit/fe86a513389e54f51de65a4288d1c1b123a62898))

- Streamline CI checks and improve code clarity in cli.py and fhir_validation.py
  ([`b876dce`](https://github.com/alvinhenrick/fhir-synth/commit/b876dce7840a00c0d4ab8ebbf1a054f563b22ebf))


## v1.5.0 (2026-03-11)

### Features

- Add comprehensive guidelines for patient variation, comorbidity patterns, and realism in FHIR
  resource generation
  ([`2653c2d`](https://github.com/alvinhenrick/fhir-synth/commit/2653c2ddef3de3991bb4ac7697821d55ecc9211a))

- Add fix_naive_date_times function to handle naive datetime patterns
  ([`db31ab1`](https://github.com/alvinhenrick/fhir-synth/commit/db31ab148ab7c4b43713010ef4b52b04545c4553))

- Enforce timezone-aware DateTime handling and update related documentation
  ([`b3fb3c1`](https://github.com/alvinhenrick/fhir-synth/commit/b3fb3c1a1df27f32ddb2dc92e70487232e2eb14d))

- Enhance architecture diagram with improved formatting and connections
  ([`3350977`](https://github.com/alvinhenrick/fhir-synth/commit/3350977280782028b9167ec4aefb6f25a891e2c8))

- Enhance patient resource generation with realistic demographics and encounter details
  ([`3ff5f2c`](https://github.com/alvinhenrick/fhir-synth/commit/3ff5f2c0c98435b0065fa2a337278e9dacb418a1))

- Implement EMPI prompt generation and FHIR resource validation
  ([`c690d1d`](https://github.com/alvinhenrick/fhir-synth/commit/c690d1d1a2a106f84b72813cad12b778cc6ead80))

- Improve code formatting and readability in cli.py and fhir_spec.py
  ([`bf7a352`](https://github.com/alvinhenrick/fhir-synth/commit/bf7a352274f74cd09afc7d43a0cb93a74b8e6e22))

- Refine FHIR spec documentation and error handling guidelines
  ([`bf484dc`](https://github.com/alvinhenrick/fhir-synth/commit/bf484dc4c6ed0d3f471c11e6a9a60e8fe23002a6))

- Remove build_bundle_code_prompt function and update related references
  ([`cb3a905`](https://github.com/alvinhenrick/fhir-synth/commit/cb3a905f4f292d8248c7fbb3c56626b7a2e793d3))

- Remove build_rules_prompt function and related references
  ([`584a95d`](https://github.com/alvinhenrick/fhir-synth/commit/584a95d3ca603693a7b903360e8314121f057ddb))

- Remove fix_naive_date_times function and update related references
  ([`3b0baf0`](https://github.com/alvinhenrick/fhir-synth/commit/3b0baf020f56a4341ea68cf421891292b0153aec))

- Remove print_quality_report function and simplify grade calculation logic
  ([`f3a2bd8`](https://github.com/alvinhenrick/fhir-synth/commit/f3a2bd8b597eba2d2e4ecf3719866fbf2379d5d4))

- Remove unused imports for improved code cleanliness in constants.py, fhir_spec.py, manager.py, and
  test_prompts.py
  ([`e87a7ac`](https://github.com/alvinhenrick/fhir-synth/commit/e87a7ac23f5ce914b49fc9f9ac866764c5981ba8))

- Support multiple FHIR versions (R4B, STU3) in prompts and documentation
  ([`fa0005e`](https://github.com/alvinhenrick/fhir-synth/commit/fa0005e6645d9461d1825feb0108fc74d700d7ce))

- Update architecture diagram with enhanced theme variables for improved clarity
  ([`5022f7d`](https://github.com/alvinhenrick/fhir-synth/commit/5022f7d1d56d076070451f932073a65162e1de33))

- Update hard rules and EMPI linkage requirements for clarity and precision
  ([`da0a556`](https://github.com/alvinhenrick/fhir-synth/commit/da0a5568f76e691a0287eb8ecca426984712f62f))

- Update validation step to use model_dump with exclude_none and json mode
  ([`4a0326e`](https://github.com/alvinhenrick/fhir-synth/commit/4a0326e3e64aeae2ba9fb681292f36b6dfed65ef))


## v1.4.0 (2026-03-03)

### Code Style

- Clean up docstring formatting and remove unnecessary whitespace
  ([`0455db1`](https://github.com/alvinhenrick/fhir-synth/commit/0455db1a8f977b47a2b5ac2a8ad435720f8ad82b))

### Documentation

- Update documentation to include Faker integration and inspiration source
  ([`98fba67`](https://github.com/alvinhenrick/fhir-synth/commit/98fba6737d8476638625e71113a86cd5c559ebf9))

### Features

- Enhance patient data generation with demographic diversity, comorbidity realism, and SDOH
  observations
  ([`001f054`](https://github.com/alvinhenrick/fhir-synth/commit/001f0540c826e57c1bd11572c98320eac2245457))


## v1.3.0 (2026-03-01)

### Code Style

- Fix formatting issues in docstrings and remove unnecessary imports
  ([`986f511`](https://github.com/alvinhenrick/fhir-synth/commit/986f511ed2db9d452d1bf94e8adb5a126e0ab3fd))

### Features

- Add E2B executor backend for running code in isolated micro-VMs
  ([`a5502b9`](https://github.com/alvinhenrick/fhir-synth/commit/a5502b9d9b316a705dfdc9a5839db4931b4f2831))

- Add Faker library for generating realistic demographic data
  ([`af00d49`](https://github.com/alvinhenrick/fhir-synth/commit/af00d49a38a6acd1452674cddb0cff29cb2aa9dd))

- Implement pluggable executor backends for running LLM-generated code
  ([`41b2370`](https://github.com/alvinhenrick/fhir-synth/commit/41b23700c0229d2f0a99b746fa7900947ab9032e))


## v1.2.0 (2026-03-01)

### Code Style

- Clean up code formatting and remove unnecessary whitespace
  ([`7edbd90`](https://github.com/alvinhenrick/fhir-synth/commit/7edbd90fde94efca92fc62ff3ae03924cefdaf59))

### Documentation

- Update changelog format and mkdocs configuration for snippets
  ([`f902076`](https://github.com/alvinhenrick/fhir-synth/commit/f9020766615e04d40a9f8a72c9fd57d900d9e1da))

- Update documentation for LLM providers and AWS Bedrock integration
  ([`18700ac`](https://github.com/alvinhenrick/fhir-synth/commit/18700acaf78cdae7f82c57718c945c9629221e93))


## v1.1.0 (2026-02-28)

### Documentation

- Update documentation for fhir-synth CLI; enhance output modes and AWS Bedrock integration details
  ([`1c4284b`](https://github.com/alvinhenrick/fhir-synth/commit/1c4284bac5f189fedf2dd7900ebeb732b168e20f))

### Features

- Add AWS Bedrock support; include options for AWS profile and region in CLI
  ([`439233c`](https://github.com/alvinhenrick/fhir-synth/commit/439233c2bafbc7fd62b6d436a550e9894315432c))

- Add code quality scoring and robust error handling; enhance import validation and auto-fixing
  ([`4bd9282`](https://github.com/alvinhenrick/fhir-synth/commit/4bd92822aedeb952769c1530d9a0812a98b5fcc7))

- Add Makefile for build automation and improve code formatting in metrics and prompts
  ([`e60124a`](https://github.com/alvinhenrick/fhir-synth/commit/e60124a2704705b04a62d129db4fffe898722477))

- Add mypy overrides for boto3 to ignore missing imports
  ([`45a3590`](https://github.com/alvinhenrick/fhir-synth/commit/45a3590cef72b897041afdf1ba8a419258650b1b))

- Enhance import handling with introspection for FHIR resources and data types
  ([`8d38bff`](https://github.com/alvinhenrick/fhir-synth/commit/8d38bfff800949503bbc4e9a4f5cb30c79ce6f72))

### Refactoring

- Improve formatting of code quality report output in metrics.py
  ([`baff8a6`](https://github.com/alvinhenrick/fhir-synth/commit/baff8a677de80b5185586dd4ad373b7fd339f145))

- Improve readability of AWS region retrieval logic in llm.py
  ([`d1ae95e`](https://github.com/alvinhenrick/fhir-synth/commit/d1ae95edd96d3d479f1127f8b9d3b5a45f0d2d3d))


## v1.0.0 (2026-02-25)

- Initial Release
