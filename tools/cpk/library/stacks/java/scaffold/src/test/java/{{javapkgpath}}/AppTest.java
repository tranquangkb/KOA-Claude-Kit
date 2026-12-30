package {{javapkg}};

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class AppTest {
    @Test
    void healthIsOk() {
        assertEquals("ok", App.health());
    }
}
