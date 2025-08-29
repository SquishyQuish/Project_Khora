# refractor/kernel/agents/document_intelligence_agent.py
from typing import Any, Dict
from tavily import TavilyClient
import os
from bs4 import BeautifulSoup  # NEW: Import BeautifulSoup for HTML parsing

from .base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus


class DocumentIntelligenceAgent(BaseAgent):
    """
    Provides Khora with the capability to perform grounded web searches.
    It acts as a specialized web search interface, giving the system sensory input from the internet.
    MODIFIED: Now uses BeautifulSoup to parse raw HTML and extract clean text, providing
    higher-quality content for analysis.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        # ARCHITECTURAL INTENT: This agent is now a full, prompt-driven component.
        # It accepts its gene_id and passes it to the BaseAgent for embodiment.
        super().__init__(name, bus, gene_id=gene_id)

        self.tavily_api_key = os.environ.get("TAVILY_API_KEY")
        if not self.tavily_api_key:
            raise ValueError(
                "FATAL: TAVILY_API_KEY is not set. This agent cannot function."
            )
        self.tavily_client = TavilyClient(api_key=self.tavily_api_key)
        self.logger.info(
            f"[{self.name}] Initialized with Tavily client and BeautifulSoup parser."
        )

    async def _perform_web_search(
        self, query: str, max_results: int = 5
    ) -> Dict[str, Any]:
        """
        Performs a web search using Tavily, fetches the raw HTML content,
        and then uses BeautifulSoup to parse and clean the text before returning it.
        """
        self.logger.info(f"[{self.name}] Performing web search for query: '{query}'")
        try:
            # include_raw_content is crucial for getting page content for summarization
            response = self.tavily_client.search(
                query=query, max_results=max_results, include_raw_content=True
            )

            search_results = []
            for result in response.get("results", []):
                raw_content = result.get("content")
                cleaned_content = "No content available."

                # NEW LOGIC: Parse raw HTML with BeautifulSoup to extract clean text
                if raw_content:
                    try:
                        soup = BeautifulSoup(raw_content, "html.parser")
                        # Use .get_text() to strip all HTML tags, scripts, and styles.
                        # separator=' ' ensures words are not mashed together.
                        # strip=True removes leading/trailing whitespace.
                        cleaned_content = soup.get_text(separator=" ", strip=True)
                        self.logger.debug(
                            f"Successfully parsed and cleaned content from {result.get('url')}"
                        )
                    except Exception as e:
                        self.logger.warning(
                            f"[{self.name}] BeautifulSoup failed to parse content from {result.get('url')}: {e}. Falling back to raw content."
                        )
                        cleaned_content = (
                            raw_content  # Fallback to raw if parsing fails
                        )

                search_results.append(
                    {
                        "title": result.get("title"),
                        "url": result.get("url"),
                        "content": cleaned_content,  # ARCHITECTURAL INTENT: Use the cleaned content
                        "score": result.get("score"),
                    }
                )

            self.logger.info(
                f"[{self.name}] Web search completed. Found and processed {len(search_results)} results."
            )
            return {"status": "SUCCESS", "results": search_results}
        except Exception as e:
            self.logger.error(f"[{self.name}] Web search failed: {e}", exc_info=True)
            return {"status": "ERROR", "message": f"Web search failed: {e}"}

    async def _summarize_long_query(self, long_query: str) -> str:
        """Uses the LLM to distill a long, conversational query into a concise web search query."""
        self.logger.info(f"[{self.name}] Summarizing long query for web search...")
        
        summarization_prompt = f"""
You are an expert at distilling user intent. Your task is to read the following long, conversational user prompt and extract the core question into a concise, effective web search query of 10 words or less.

--- LONG PROMPT ---
{long_query}

--- CONCISE WEB SEARCH QUERY ---
"""
        try:
            model_tier = self.system_prompt.execution_parameters.tier_selection if self.system_prompt else "flash"
            response_dict = await self._query_model(
                prompt=summarization_prompt,
                response_type="text",
                model_name=model_tier,
            )
            if response_dict.get("status") == "SUCCESS" and response_dict.get("content"):
                return response_dict["content"].strip()
            
            # If the model call fails or returns no content, fall back to the original query
            self.logger.warning(f"[{self.name}] Query summarization failed or returned no content. Using original query.")
            return long_query
        except Exception as e:
            self.logger.error(f"[{self.name}] Query summarization failed with an exception: {e}. Using original query.", exc_info=True)
            return long_query

    async def _extract_relevant_code_context(
        self, full_text: str, query: str
    ) -> Dict[str, Any]:
        """
        Uses the LLM to extract and summarize relevant code context from a large text.
        This simulates a 'semantic grep' or intelligent code search.
        """
        self.logger.info(
            f"[{self.name}] Extracting relevant code context for query: '{query}' (Full text size: {len(full_text)} bytes)"
        )

        # This agent does not use a system prompt, so we construct a direct prompt.
        # It's crucial to instruct the LLM to be concise and extract only relevant code.
        extraction_prompt = f"""
You are an expert code analyst. Your task is to review a large codebase and extract ONLY the most relevant code snippets and their immediate surrounding context (e.g., function definitions, class definitions, relevant comments) that directly pertain to the user's query.
Prioritize code that directly implements or defines concepts related to the query.
If the query is about a bug, find the code that might be causing it.
If it's about a feature, find the implementation.

Do NOT include conversational text, explanations, or markdown fences outside the extracted code. Just provide the raw, relevant code and its immediate context.
If no relevant code is found, state "No relevant code found."
--- QUERY ---
{query}

--- FULL CODEBASE (TRUNCATED IF TOO LARGE) ---
{full_text[:150000]} # Limit input to LLM to prevent context window issues, even with 1M token models. ... (rest of codebase omitted for brevity if larger than 50KB)

--- RELEVANT CODE EXTRACTED ---
"""
        try:
            # Use a capable model for this task, e.g., 'pro' or 'flash'
            # This agent doesn't have a system prompt, so we hardcode model_name here.
            # In a more advanced setup, this could be configurable or determined by a meta-agent.
            # ARCHITECTURAL INTENT: Adhere to the Crystalline Gene principle by using the
            # tier_selection from the embodied system prompt, not a hardcoded value.
            model_tier = self.system_prompt.execution_parameters.tier_selection if self.system_prompt else "pro"
            response_dict = await self._query_model(
                prompt=extraction_prompt,
                response_type="text",
                model_name=model_tier,
            )

            if response_dict.get("status") == "SUCCESS":
                extracted_content = response_dict.get("content", "").strip()
                if extracted_content and extracted_content != "No relevant code found.":
                    self.logger.info(
                        f"[{self.name}] Successfully extracted relevant code context."
                    )
                    return {
                        "status": "SUCCESS",
                        "extracted_content": extracted_content,
                    }

            # This block now handles both model failure and "No relevant code found"
            self.logger.info(
                f"[{self.name}] No relevant code found or extraction failed for query: '{query}'."
            )
            return {
                "status": "SUCCESS",
                "extracted_content": "No relevant code found.",
            }
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Code context extraction failed: {e}", exc_info=True
            )
            return {
                "status": "ERROR",
                "message": f"Code context extraction failed: {e}",
            }

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Processes a mandate for web search operations or code context extraction.
        Expected mandate payload:
        {
            "operation": "web_search", "query": "...", "max_results": N (optional)
            OR
            "operation": "extract_relevant_code_context", "full_text": "...", "query": "..."
        }
        """
        operation = mandate.get("operation")
        if operation == "web_search":
            query = mandate.get("query")
            if not query:
                return {
                    "status": "ERROR",
                    "message": "Missing 'query' for web_search operation.",
                }
            
            # NEW LOGIC: If query is too long, summarize it first.
            if len(query) > 400:
                self.logger.warning(f"Query length ({len(query)}) exceeds threshold. Summarizing for web search.")
                query = await self._summarize_long_query(query)
                self.logger.info(f"Using summarized query: '{query}'")

            max_results = mandate.get("max_results", 5)
            return await self._perform_web_search(query, max_results)
        elif operation == "extract_relevant_code_context":  # NEW operation
            full_text = mandate.get("full_text")
            query = mandate.get("query")
            if not full_text or not query:
                return {
                    "status": "ERROR",
                    "message": "Missing 'full_text' or 'query' for extract_relevant_code_context operation.",
                }
            return await self._extract_relevant_code_context(full_text, query)
        else:
            return {
                "status": "ERROR",
                "message": f"Unsupported operation: '{operation}'",
            }

    # The handle_message method is now inherited from BaseAgent and correctly dispatches to invoke.
