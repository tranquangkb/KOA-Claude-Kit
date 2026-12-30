package {{javapkg}};

/** Starter class created by KOA Kit. The first task in tasks/ replaces it. */
public final class App {
    private App() {}

    /** Returns "ok"; a smoke test calls it to prove the build and tests run. */
    public static String health() {
        return "ok";
    }

    public static void main(String[] args) {
        System.out.println(health());
    }
}
