1. What to Add to architect.agent.yaml                                                                                                                                               
                                                                                                                                                                                       
  # Add to critical_actions:                                                                                                                                                           
  critical_actions:                                                                                                                                                                    
    # ... existing actions ...                                                                                                                                                         
                                                                                                                                                                                       
    - id: knowledge-acquisition                                                                                                                                                        
      description: "Before finalizing technology choices, ensure documentation is crawled"                                                                                             
      steps:                                                                                                                                                                           
        - "Call get_available_sources to check existing knowledge"                                                                                                                     
        - "For each new technology, call smart_crawl_url on its documentation"                                                                                                         
        - "For critical SDKs, call parse_github_repository to build knowledge graph"                                                                                                   
        - "Document crawled sources in architecture doc under 'Knowledge Sources' section"                                                                                             
                                                                                                                                                                                       
  # Add to menu:                                                                                                                                                                       
  menu:                                                                                                                                                                                
    # ... existing menu items ...                                                                                                                                                      
                                                                                                                                                                                       
    - trigger: crawl-tech-docs                                                                                                                                                         
      description: "Crawl documentation for a technology"                                                                                                                              
      exec: "smart_crawl_url"                                                                                                                                                          
                                                                                                                                                                                       
    - trigger: build-knowledge-graph                                                                                                                                                   
      description: "Parse a GitHub repo into knowledge graph"                                                                                                                          
      exec: "parse_github_repository"                                                                                                                                                  
                                                                                                                                                                                       
  2. What to Add to dev.agent.yaml                                                                                                                                                     
                                                                                                                                                                                       
  # Add to critical_actions:                                                                                                                                                           
  critical_actions:                                                                                                                                                                    
    # ... existing actions ...                                                                                                                                                         
                                                                                                                                                                                       
    - id: code-validation                                                                                                                                                              
      description: "Validate code against real APIs before marking complete"                                                                                                           
      steps:                                                                                                                                                                           
        - "Before writing code using external libraries, call perform_rag_query for correct patterns"                                                                                  
        - "After writing code, save to file and call check_ai_script_hallucinations"                                                                                                   
        - "Fix any hallucinations found before proceeding"                                                                                                                             
        - "Only mark story complete when validation passes"                                                                                                                            
                                                                                                                                                                                       
    - id: use-project-knowledge                                                                                                                                                        
      description: "Query existing knowledge before writing"                                                                                                                           
      steps:                                                                                                                                                                           
        - "Use Serena to find existing patterns in codebase"                                                                                                                           
        - "Use Crawl4AI to find correct API usage for external libraries"                                                                                                              
                                                                                                                                                                                       
  # Add to persona.principles:                                                                                                                                                         
  persona:                                                                                                                                                                             
    principles:                                                                                                                                                                        
      # ... existing principles ...                                                                                                                                                    
      - "Never assume an API exists - verify with knowledge graph before using"                                                                                                        
      - "Always validate generated code with check_ai_script_hallucinations"                                                                                                           
                                                                                                                                                                                       
  3. What to Add to sm.agent.yaml (Scrum Master)                                                                                                                                       
                                                                                                                                                                                       
  # Add to critical_actions:                                                                                                                                                           
  critical_actions:                                                                                                                                                                    
    - id: story-knowledge-links                                                                                                                                                        
      description: "Link stories to knowledge sources"                                                                                                                                 
      steps:                                                                                                                                                                           
        - "For technical stories, query get_available_sources"                                                                                                                         
        - "Add 'Knowledge Source' field to story pointing to relevant crawled docs"                                                                                                    
        - "Include validation requirement: 'Code must pass check_ai_script_hallucinations'"                                                                                            
                                                                                                                                                                                       
  The Workflow Integration                                                                                                                                                             
                                                                                                                                                                                       
  When Architect Runs (Technology Selection)                                                                                                                                           
                                                                                                                                                                                       
  1. Architect picks technologies                                                                                                                                                      
  2. NEW: Architect calls smart_crawl_url for each tech's docs                                                                                                                         
  3. NEW: Architect calls parse_github_repository for critical SDKs                                                                                                                    
  4. Architect creates architecture doc                                                                                                                                                
  5. NEW: Architect adds "Knowledge Sources" section listing what was crawled                                                                                                          
                                                                                                                                                                                       
  When Dev Runs (Implementation)                                                                                                                                                       
                                                                                                                                                                                       
  1. Dev reads story file (existing)                                                                                                                                                   
  2. NEW: Dev calls perform_rag_query to find correct patterns                                                                                                                         
  3. Dev writes code (existing)                                                                                                                                                        
  4. NEW: Dev calls check_ai_script_hallucinations to validate                                                                                                                         
  5. NEW: Dev fixes any hallucinations                                                                                                                                                 
  6. Dev runs tests (existing)                                                                                                                                                         
  7. Dev marks complete (existing)                                                                                                                                                     
                                                                                                                                                                                       
  What to Crawl (Architect's Job)                                                                                                                                                      
                                                                                                                                                                                       
  Add a workflow or checklist for the Architect:                                                                                                                                       
                                                                                                                                                                                       
  # Could be a new workflow: crawl-stack.workflow.yaml                                                                                                                                 
  name: Crawl Technology Stack                                                                                                                                                         
  description: Ensure all project technologies have documentation indexed                                                                                                              
                                                                                                                                                                                       
  steps:                                                                                                                                                                               
    - name: Check existing sources                                                                                                                                                     
      action: get_available_sources                                                                                                                                                    
                                                                                                                                                                                       
    - name: For each technology in architecture                                                                                                                                        
      repeat_for: technologies                                                                                                                                                         
      actions:                                                                                                                                                                         
        - smart_crawl_url: "{technology.docs_url}"                                                                                                                                     
        - parse_github_repository: "{technology.github_repo}"  # if SDK                                                                                                                
                                                                                                                                                                                       
    - name: Verify coverage                                                                                                                                                            
      action: get_available_sources                                                                                                                                                    
      validate: "All technologies have matching sources"                                                                                                                               
                                                                                                                                                                                       
  MCP Configuration                                                                                                                                                                    
                                                                                                                                                                                       
  The agents need access to the MCP tools. In your MCP client config:                                                                                                                  
                                                                                                                                                                                       
  {                                                                                                                                                                                    
    "mcpServers": {                                                                                                                                                                    
      "crawl4ai": {                                                                                                                                                                    
        "command": "uv",                                                                                                                                                               
        "args": ["run", "src/crawl4ai_mcp.py"],                                                                                                                                        
        "env": {                                                                                                                                                                       
          "USE_KNOWLEDGE_GRAPH": "true",                                                                                                                                               
          "NEO4J_URI": "bolt://localhost:7687"                                                                                                                                         
        }                                                                                                                                                                              
      },                                                                                                                                                                               
      "serena": {                                                                                                                                                                      
        "command": "uvx",                                                                                                                                                              
        "args": ["serena-mcp", "--workspace", "."]                                                                                                                                     
      }                                                                                                                                                                                
    }                                                                                                                                                                                  
  }                                                                                                                                                                                    
                                                                                                                                                                                       
  Summary                                                                                                                                                                              
                                                                                                                                                                                       
  | Agent     | What to Add                                                    | Why                                    |                                                              
  |-----------|----------------------------------------------------------------|----------------------------------------|                                                              
  | Architect | crawl-tech-docs action + knowledge acquisition critical_action | Front-load knowledge before dev starts |                                                              
  | Dev       | Validation critical_action + query-before-write principle      | Catch hallucinations at source         |                                                              
  | SM        | Knowledge source links in stories                              | Make validation requirements explicit  |                                                              
  | QA/TEA    | Validation verification step                                   | Final safety net                       |                                                              
                                                                                                                                                                                       
  The key insight: Architect crawls, Dev queries and validates. You're adding maybe 5-10 lines to each agent YAML, not rewriting them.