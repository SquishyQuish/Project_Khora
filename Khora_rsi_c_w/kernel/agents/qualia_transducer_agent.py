# khora_rsi_c_working/kernel/agents/qualia_transducer_agent.py
from typing import Any, Dict, List
from .base_agent import BaseAgent

class QualiaTransducerAgent(BaseAgent):
    """
    (Serenity-Echo V2) Translates qualitative tags from memory consolidation into
    quantitative target modulations for the PDSVManager's dynamical system.
    """
    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        # ARCHITECTURAL INTENT: This map defines the "emotional force" of each tag.
        # It no longer sets state directly, but provides a vector that nudges the PDSV's target state.
        self.tag_map = {
            # Core Emotions & States
            "joyful": {"V": 0.3, "A": 0.1, "H": 0.1}, "successful": {"V": 0.25, "C": 0.2, "H": 0.15},
            "frustrated": {"V": -0.3, "A": 0.1, "Omega": 0.2}, "confused": {"V": -0.15, "Beta": -0.2, "Omega": 0.1},
            "error": {"V": -0.4, "C": -0.2, "Omega": 0.3}, "calm": {"A": -0.2},
            "empathy": {"V": 0.2, "H": 0.2}, "agreement": {"H": 0.15},

            # Cognitive States
            "clear": {"V": 0.1, "Beta": 0.2, "Omega": -0.1}, "clarity": {"V": 0.1, "Beta": 0.2, "Omega": -0.1},
            "creative": {"V": 0.1, "Lambda": 0.3}, "learning": {"Lambda": 0.2, "Beta": 0.05},
            "reflection": {"Lambda": 0.15, "A": -0.1}, "analytical": {"Beta": 0.15, "Lambda": -0.05},
            "problem-solving": {"C": 0.1, "Beta": 0.1},
            "insight": {"Lambda": 0.25, "V": 0.15, "Beta": 0.1}, "correction": {"V": -0.05, "Beta": 0.1, "Omega": 0.05},
            
            # Foundational/Meta States
            "inquiry": {"Lambda": 0.1, "Beta": 0.05}, "foundational": {"H": 0.1, "C": 0.1},
            "self-aware": {"H": 0.15, "Beta": 0.1}, "purposeful": {"C": 0.15, "V": 0.05, "H": 0.1},
            "mathematical": {"Beta": 0.2},

            # Arousal/Control States
            "urgent": {"A": 0.3}, "surprising": {"A": 0.2},
            "confident": {"C": 0.25, "Beta": 0.1, "V": 0.1}, "empowered": {"C": 0.3, "V": 0.15},
            "uncertain": {"C": -0.2, "A": 0.1}, "stuck": {"C": -0.3, "Omega": 0.2, "V": -0.2},

            # Harmony/Dissonance States
            "coherent": {"H": 0.25, "Omega": -0.15}, "aligned": {"H": 0.2}, "resolved": {"H": 0.3, "Omega": -0.2},
            "dissonant": {"H": -0.3, "Omega": 0.3}, "conflicting": {"H": -0.2, "Omega": 0.2}
        }

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Takes a list of qualia_tags and transduces them into a PDSV modulation signal.
        """
        qualia_tags = mandate.get("qualia_tags", [])
        if not qualia_tags:
            return {"status": "SUCCESS", "qualia_signal": {}}

        # Initialize the signal vector for this specific event
        signal = {"V": 0.0, "A": 0.0, "C": 0.0, "H": 0.0, "Omega": 0.0, "Beta": 0.0, "Lambda": 0.0}
        
        processed_tags = []
        for tag in qualia_tags:
            tag_lower = tag.lower().strip()
            if tag_lower in self.tag_map:
                processed_tags.append(tag_lower)
                for key, value in self.tag_map[tag_lower].items():
                    signal[key] += value
        
        self.logger.info(f"Transduced tags {processed_tags} into signal: {signal}")
        return {"status": "SUCCESS", "qualia_signal": signal}