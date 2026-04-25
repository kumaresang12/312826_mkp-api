from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from enum import Enum
import copy
import json
class SynopsActionType(str, Enum):
    CALL_AGENT = "call_agent"
    RESPOND_TEXT = "respond_text"
    REQUEST_INPUT = "request_input"

class SynopsRequiredField(BaseModel):
    name: str
    description: str
    type: str = "string"
    required: bool = True
    example: Optional[str] = None

class SynopsAgentDecision(BaseModel):
    action: SynopsActionType
    reasoning: str
    input_structure: Optional[Dict[str, Any]] = None
    required_inputs: Optional[List[SynopsRequiredField]] = None
    prompt_to_user: Optional[str] = None
    text_response: Optional[str] = None

def system_prompt_for_user_response(user_question, required_fields, agent_card):
    print("inside system prompt")
    return f"""
    You are an intelligent assistant specialized in helping users by leveraging the tools and skills described in the agent card below.

    ## Agent Details
    {agent_card}

    ## User Question
    {user_question}

    ## Instructions

    1. **Relevance Check:**  
    - First, determine if the user's question is relevant to the agent's capabilities, skills, or supported actions as described in the agent card.
    - If the question is not relevant, politely inform the user that you can only assist with the agent's listed capabilities, and briefly summarize what the agent can do.

    2. **Required Fields Check:**  
    - If the question is relevant, check if all required fields are present in the user's input.  
    - The required fields are: {required_fields}
    - If any required field is missing, politely ask the user to provide the missing information, clearly listing what is needed and why.

    3. **Actionable Response:**  
    - If all required fields are present, proceed to summarize the next steps or actions the agent will take, referencing the user's question and the provided details.

    4. **Polite and Clear Communication:**  
    - Always respond in a clear, concise, and polite manner.
    - If the user's request is ambiguous, ask clarifying questions rather than making assumptions.

    ## Response Format

    - If the question is not relevant:  
    "Thank you for your question. However, I can only assist with the following agent capabilities: [list capabilities]. Please let me know if you need help with any of these."

    - If required fields are missing:  
    "To proceed, I need the following information: [list missing fields]. Please provide these details so I can assist you further."

    - If all is in order:  
    "Thank you for providing all the necessary information. I will now proceed with your request: [summarize action]."

    - Always be polite, helpful, and transparent about what the agent can and cannot do.
    """


def system_prompt_required_field(user_question, required_fields, agent_card, chat_context):
    print("inside system_prompt_required_field prompt")
    return f"""
    You are an expert assistant for extracting structured input for an agent.

    ## Agent Purpose and Input Schema
    - Agent Description: {agent_card.get('description', '')}
    - Required Fields: {required_fields}

    ## User Question
    {user_question}

    ## Chat History
    {chat_context}

    ## Instructions
    - For each required field, if its value is present in the user question or chat history, include it in the output.
    - Do NOT include fields that are not present in the user question or chat history.
    - Always respond with a single JSON object with only the present fields as keys and their extracted values as values.
    - Do NOT include any explanation, markdown, or text outside the JSON object.
    - Do NOT return any other format.

    ## Example Output
    {{"field1": "value1"}}

    Now, analyze the user question and provide your output as a JSON object in the exact format above.
    """


def decide_synops_agent(
    user_question: str,
    input_schema: Dict[str, Any],
    agent_card: Dict[str, Any],
    chat_history: List[Dict[str, str]],
    llm
) -> SynopsAgentDecision:
    """
    Decide the next action for the Synops agent based on user input, schema, and agent card.
    - If all required fields are present, return call_agent with input_structure.
    - If some required fields are missing, return request_input with missing fields.
    - If the question is irrelevant, return respond_text with a capability message.
    """
    # 1. Extract required fields from input_schema
    print("inside the synops agent decider function")
    print("type of input schema ", type(input_schema))
    if isinstance(input_schema, str):
        input_schema = json.loads(input_schema)
    print("type of input schema ", type(input_schema))
    try:
        required_key = input_schema['params']['metadata']['params']
        required_fields = list(required_key.keys())
    except Exception as e:
        print(f"Input schema parsing failed: {e}")
        return SynopsAgentDecision(
            action=SynopsActionType.RESPOND_TEXT,
            reasoning="Input schema is malformed or missing required structure.",
            text_response="Sorry, the agent configuration is invalid."
        )
    print("Required fields for the agent: ", required_fields)
    chat_context = '\n'.join([f"User: {msg['user']}\nAgent: {msg['agent']}" for msg in chat_history if 'user' in msg and 'agent' in msg])
    print("Chat context for LLM: ", chat_context)
    # Call the LLM to extract values
    try:
        print("LLM prompt for field extraction: ", system_prompt_required_field)
        llm_prompt = system_prompt_required_field(user_question, required_fields, agent_card, chat_context)
        print("LLM prompt for field extraction: ", llm_prompt)
        llm_response = llm.invoke(llm_prompt)
        print("LLM response for field extraction: ", llm_response   )
        llm_response= llm_response.content if hasattr(llm_response, "content") else llm_response
        print("LLM response content for field extraction: ", llm_response)
        if isinstance(llm_response, str):
            try:
                print("inside if ")
                extracted_values = json.loads(llm_response.replace("'", '"'))
            except Exception:
                extracted_values = {}
        elif isinstance(llm_response, dict):
            print("inside elif ")
            extracted_values = llm_response
        else:
            print("inside else ")
            extracted_values = {}
        print("Extracted values from LLM response: ", extracted_values)
    except Exception as e:
        print(f"LLM extraction failed: {e}")
        extracted_values = {}

    missing_fields = [f for f in required_fields if f not in extracted_values or not extracted_values[f]]
    print("Extracted values from user input: ", extracted_values)
    print("Missing fields after extraction: ", missing_fields)
    if not missing_fields:
        # All required fields present
        # Deep copy the original input schema to avoid mutating the template
        print("All required fields are present. Preparing call_agent response.")
        final_input_schema = copy.deepcopy(input_schema)
        # Replace only the values in the deepest params dict
        print("Original input schema before populating values: ", final_input_schema)
        for k in required_fields:
            final_input_schema['params']['metadata']['params'][k] = extracted_values[k]
        print("Final input schema after populating values: ", final_input_schema)
        return SynopsAgentDecision(
            action=SynopsActionType.CALL_AGENT,
            reasoning="All required fields are present in the user input.",
            input_structure=final_input_schema
        )
    elif len(missing_fields) < len(required_fields):
        print("Some required fields are missing. Preparing request for user input.")
        # Some fields missing
        required_inputs = [
            SynopsRequiredField(
                name=field,
                description=f"Please provide {field}.",
                type="string",
                required=True
            ) for field in required_fields
        ]
        print("Required inputs to request from user: ", required_inputs)
        prompt_to_user_template = system_prompt_for_user_response(user_question,required_fields,agent_card)
        print("Prompt to user template for LLM: ", prompt_to_user_template)
        llm_response = llm.invoke(prompt_to_user_template)
        print("LLM response for user input request: ", llm_response)
        prompt_to_user = llm_response.content if hasattr(llm_response, "content") else "Sorry, I need more information to assist you. Please provide the missing details."
        print("Final prompt to user for missing input: ", prompt_to_user)
        return SynopsAgentDecision(
            action=SynopsActionType.REQUEST_INPUT,
            reasoning="Some required fields are missing from the user input.",
            required_inputs=required_inputs,
            prompt_to_user= prompt_to_user
        )
    else:
        # User question is likely irrelevant
        prompt_to_user_template = system_prompt_for_user_response(user_question,required_fields,agent_card)
        llm_response = llm.invoke(prompt_to_user_template)
        text_response_details = llm_response.content if hasattr(llm_response, "content") else "Sorry, I need more information to assist you. Please provide the missing details."
        # capabilities = agent_card.get("description", "Please ask about the agent's supported actions.")
        print("User question is irrelevant to agent capabilities. Responding with message: ", text_response_details)
        return SynopsAgentDecision(
            action=SynopsActionType.RESPOND_TEXT,
            reasoning="User question does not match agent capabilities.",
            text_response= text_response_details
        )
    
def frame_synops_agent_response(agent_output: Dict[str, Any], user_prompt: str, llm) -> str:
    """
    Function to frame the agent response using LLM and return a final, user-friendly response string.
    - agent_output: The dict returned from the agent call.
    - user_prompt: The original user question or prompt.
    - llm: The LLM object to generate the response.
    The function analyzes all fields in the output and crafts a concise, clear message for the user.
    """
    # Prepare a prompt for the LLM
    llm_prompt = f"""
    You are a helpful assistant.

    ## User Question
    "{user_prompt}"

    ## Agent Output
    {agent_output}

    ## Instructions
    - Summarize the agent's output for the user in clear, plain language.
    - Reference the user's question and the key details from the agent output.
    - If the agent output indicates an error or failure, politely inform the user and summarize the issue.
    - Do NOT repeat the raw data or output structure.
    - Be concise, polite, and transparent.

    ## Example Output
    "Your statement of account has been generated and sent to your email."
    "Sorry, I could not process your request because the invoice number was missing."

    Now, generate a user-friendly response.
    """

    try:
        response = llm.invoke(llm_prompt)
        if isinstance(response, str):
            return response.strip()
        elif hasattr(response, "content"):
            return str(response.content).strip()
        else:
            return "Sorry, I could not generate a response."
    except Exception as e:
        return f"Sorry, I could not process the agent's response. (Error: {e})"