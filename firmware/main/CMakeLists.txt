idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES ads1299_stack driver esp_adc esp_timer esp_wifi nvs_flash lwip bt
)
