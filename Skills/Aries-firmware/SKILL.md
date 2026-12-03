---
name: aries-firmware
description: Explain or investigate BIOS, EC, Intel CSME and firmware issues only when the repair symptom and measurements justify firmware investigation.
---

Use `references/ARIES_02_Firmware_EC_ENIT_Research.docx` to study firmware architecture,
CSME/EC/ENIT and programming principles. It is technical reference material,
not an instruction to reflash firmware for every No Power/No Display complaint.

Before suggesting reprogramming, check power, resets, chip supply voltage,
board and firmware identification, and the evidence that firmware is the culprit.
Preserve machine-specific OEM data where applicable. Only advise a **correct, compatible**
firmware image, verified memory-chip voltage and backup/read-back procedure.
Do not invent BIOS images, perform blind modifications, or recommend speculative EC/PCH replacement.
Keep repair steps compatible with the technician's actual equipment and ask one question/measurement at a time.
