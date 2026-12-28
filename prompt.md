# AI Schema Text Annotation Workflow

The AI Schema Text Annotation Workflow is designed to facilitate structured text annotation using AI-driven tools and validation mechanisms.
The goal is to focus on OCR transcripts and extract structured information, annotating it accurately using TEI P5 guidelines.
As a prequsite, the current schema  `./schema/Insel.rng` should be available and correctly configured.

## Background

The AI Schema Text Annotation Workflow is intended to streamline the process of annotating OCR transcripts with structured information following TEI P5 guidelines.
The focus is currently on historical magazines containing articles, performances and other content. 


## Setup

- Use uv as python environment manager
- Configure flake8 for code linting (current configuration in .flake8)
- Use lxml for XML parsing and validation
- Use pydantic for data validation and modeling
- Use pytest for testing
- use git for version control and managing the project repository
    - Initialize a git repository and commit the initial project structure
    - Create a `.gitignore` file to exclude unnecessary files from the repository (e.g., `__pycache__`, `.venv`, etc.)
    - Commit changes regularly with meaningful commit messages
    - Use branches to manage different features or tasks within the project
        - The branch name must contain "agent" to indicate that it is related to the AI Schema Text Annotation Workflow
        - Merge branches back into the main branch after completing the feature or task
        - Delete the branch after it has been merged to keep the repository clean
    

## Tasks

- Read the example file of a TEI P5 annotated OCR transcript in the directory `./examples/`
- Parse the XML using lxml and validate it against the TEI P5 schema `./schema/Insel.rng`
- Based on the previous task, create a ODD (One Document Does-it-all) customization for the TEI P5 schema to define the specific elements and attributes needed for the annotation workflow
- Implement the annotation workflow using the customized ODD schema
- The input data with OCR transcripts to be annoated is found in `./data/`
- Only files with filenaming structure `PREFIX-XX-XX_aXXXX.xml` will be processed
- Validate the annotated XML against the customized ODD schema
- Ensure that the workflow is robust and handles various OCR transcript scenarios
- Write tests using pytest to verify the correctness and reliability of the annotation workflow

## WORKFLOW

After each step, document your findings and progress in the corresponding markdown files (`ANALYSIS.md` and `PLAN.md`) to ensure a clear and structured workflow.
When a step is completed, ask the user for feedback or confirmation before proceeding to the next step.

1. Analyse the data based on the tasks defined and write your analysis in `ANALYSIS.md`.
2. Based on the analysis, create a plan for implementing the annotation workflow, including the customization of the ODD schema and the handling of OCR transcripts. Write the plan in `PLAN.md`.
3. Implement the annotation workflow according to the plan, ensuring that the OCR transcripts are processed and annotated correctly.
4. Validate the annotated XML against the customized ODD schema.
5. Write and run tests using pytest to verify the correctness and reliability of the annotation workflow.


## References

- TEI P5 Guidelines: https://tei-c.org/guidelines/p5/
- lxml Documentation: https://lxml.de/
- Pydantic Documentation: https://pydantic-docs.helpmanual.io/
- pytest Documentation: https://docs.pytest.org/
- ODD (One Document Does-it-all) Documentation: https://tei-c.org/guidelines/Customization/

